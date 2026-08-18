# -*- coding: utf-8 -*-
"""
图片批量预处理工具(缩放/裁剪)
- 直接运行(无参数)启动 tkinter GUI
- 带参数运行进入 CLI 模式, 可供 subprocess 调用
仅处理 jpg/jpeg/png, 不修改原图, 结果写入输出文件夹并生成 CSV 日志。
"""
import argparse
import csv
import queue
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

SUPPORTED_EXTS = (".jpg", ".jpeg", ".png")
MODE_RATIO = "ratio"       # 等比例缩放(保持宽高比)
MODE_STRETCH = "stretch"   # 强制拉伸缩放
APP_TITLE = "图片批量预处理工具"


def safe_print(*args):
    """--windowed 打包后 stdout 可能为 None, 打印需容错。"""
    try:
        print(*args, flush=True)
    except Exception:
        pass


def read_image_bgr(path):
    """PIL 读图(兼容中文路径与 EXIF 方向), 转成 OpenCV BGR。"""
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    if img.mode in ("P", "LA"):
        img = img.convert("RGBA")
    if img.mode == "RGBA":  # 透明通道合成到白底
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.getchannel("A"))
        img = bg
    else:
        img = img.convert("RGB")
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def write_image_bgr(path, img):
    """imencode + tofile 写图, 兼容中文路径。"""
    ok, buf = cv2.imencode(path.suffix.lower(), img)
    if not ok:
        return False
    buf.tofile(str(path))
    return True


def resize_image(img, target_w, target_h, mode, crop):
    """
    缩放核心逻辑:
    stretch: 直接缩放到目标宽高(画面会变形)
    ratio  : 按比例缩放进目标框(至少一边等于目标值);
             开启 crop 时先铺满目标框, 再中心裁剪到目标宽高。
    """
    h, w = img.shape[:2]
    if mode == MODE_STRETCH:
        return cv2.resize(img, (target_w, target_h), interpolation=cv2.INTER_LINEAR)
    scale = (max if crop else min)(target_w / w, target_h / h)
    new_w, new_h = max(1, round(w * scale)), max(1, round(h * scale))
    interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    img = cv2.resize(img, (new_w, new_h), interpolation=interp)
    if crop:
        x, y = (new_w - target_w) // 2, (new_h - target_h) // 2
        img = img[y:y + target_h, x:x + target_w]
    return img


def batch_process(input_dir, output_dir, target_w, target_h, mode, crop, progress_cb=None):
    """批量处理, 返回 (rows, skipped)。rows 每项: (原文件名, 新文件名, 原始尺寸, 处理后尺寸)。"""
    input_dir, output_dir = Path(input_dir), Path(output_dir)
    if not input_dir.is_dir():
        raise FileNotFoundError(f"输入文件夹不存在: {input_dir}")
    if input_dir.resolve() == output_dir.resolve():
        raise ValueError("输出文件夹不能与输入文件夹相同, 禁止覆盖原图")
    output_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in input_dir.iterdir()
                   if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS)
    rows, skipped = [], []
    for i, src in enumerate(files, 1):
        msg = f"[{i}/{len(files)}] {src.name}: "
        try:
            img = read_image_bgr(src)
            oh, ow = img.shape[:2]
            out = resize_image(img, target_w, target_h, mode, crop)
            nh, nw = out.shape[:2]
            dst = output_dir / src.name
            if not write_image_bgr(dst, out):
                raise IOError("写入失败")
            rows.append((src.name, dst.name, f"{ow}x{oh}", f"{nw}x{nh}"))
            msg += f"完成 {ow}x{oh} -> {nw}x{nh}"
        except Exception as exc:
            skipped.append(src.name)
            msg += f"跳过: {exc}"
        if progress_cb:
            progress_cb(msg)
    return rows, skipped


def write_log_csv(rows, output_dir, prefix="处理日志"):
    """生成 CSV 日志(utf-8-sig, Excel 直接打开不乱码), 返回日志路径。"""
    path = Path(output_dir) / f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["原文件名", "新文件名", "原始尺寸", "处理后尺寸"])
        writer.writerows(rows)
    return path


def run_cli(argv):
    parser = argparse.ArgumentParser(description="图片批量预处理 CLI(不启动 GUI)")
    parser.add_argument("--input", required=True, help="输入图片文件夹")
    parser.add_argument("--output", required=True, help="输出保存文件夹(不存在则自动创建)")
    parser.add_argument("--width", type=int, required=True, help="目标宽度(像素)")
    parser.add_argument("--height", type=int, required=True, help="目标高度(像素)")
    parser.add_argument("--mode", choices=(MODE_RATIO, MODE_STRETCH), default=MODE_RATIO,
                        help="缩放模式: ratio=等比例(默认), stretch=强制拉伸")
    parser.add_argument("--crop", action="store_true", help="开启中心裁剪(仅等比例模式生效)")
    parser.add_argument("--no-log", action="store_true", help="不生成 CSV 日志")
    args = parser.parse_args(argv)
    if args.width <= 0 or args.height <= 0:
        parser.error("宽/高必须为正整数")
    mode_name = "等比例缩放" if args.mode == MODE_RATIO else "强制拉伸缩放"
    safe_print(f"输入: {args.input}")
    safe_print(f"输出: {args.output}")
    safe_print(f"模式: {mode_name} | 目标: {args.width}x{args.height} | "
               f"中心裁剪: {'开' if args.crop else '关'}")
    rows, skipped = batch_process(args.input, args.output, args.width, args.height,
                                  args.mode, args.crop, progress_cb=safe_print)
    log_path = None if args.no_log else write_log_csv(rows, args.output)
    safe_print(f"处理完成: 成功 {len(rows)} 张, 跳过 {len(skipped)} 张")
    if log_path:
        safe_print(f"日志文件: {log_path}")
    return 0


def build_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext, ttk

    try:  # Windows 高分屏适配
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    root = tk.Tk()
    root.title(APP_TITLE)
    root.minsize(660, 560)

    in_var, out_var = tk.StringVar(), tk.StringVar()
    w_var, h_var = tk.StringVar(value="640"), tk.StringVar(value="640")
    mode_var = tk.StringVar(value=MODE_RATIO)
    crop_var = tk.BooleanVar(value=False)
    msg_q = queue.Queue()

    main = ttk.Frame(root, padding=10)
    main.pack(fill="both", expand=True)

    def browse(var):
        path = filedialog.askdirectory()
        if path:
            var.set(path)

    # 输入/输出文件夹
    ttk.Label(main, text="输入文件夹:").grid(row=0, column=0, sticky="w")
    ttk.Entry(main, textvariable=in_var).grid(row=0, column=1, sticky="ew", padx=6)
    ttk.Button(main, text="浏览...", command=lambda: browse(in_var)).grid(row=0, column=2)
    ttk.Label(main, text="输出文件夹:").grid(row=1, column=0, sticky="w", pady=4)
    ttk.Entry(main, textvariable=out_var).grid(row=1, column=1, sticky="ew", padx=6)
    ttk.Button(main, text="浏览...", command=lambda: browse(out_var)).grid(row=1, column=2)

    # 目标尺寸
    ttk.Label(main, text="目标宽/高:").grid(row=2, column=0, sticky="w", pady=4)
    size_box = ttk.Frame(main)
    size_box.grid(row=2, column=1, columnspan=2, sticky="w", padx=6)
    ttk.Spinbox(size_box, from_=1, to=99999, width=8, textvariable=w_var).pack(side="left")
    ttk.Label(size_box, text="x").pack(side="left", padx=4)
    ttk.Spinbox(size_box, from_=1, to=99999, width=8, textvariable=h_var).pack(side="left")
    ttk.Label(size_box, text="像素").pack(side="left", padx=4)

    # 缩放模式 + 中心裁剪
    ttk.Label(main, text="缩放模式:").grid(row=3, column=0, sticky="w", pady=4)
    mode_box = ttk.Frame(main)
    mode_box.grid(row=3, column=1, columnspan=2, sticky="w", padx=6)
    ttk.Radiobutton(mode_box, text="等比例缩放", value=MODE_RATIO, variable=mode_var,
                    command=lambda: crop_cb.state(["!disabled"])).pack(side="left")
    ttk.Radiobutton(mode_box, text="强制拉伸缩放", value=MODE_STRETCH, variable=mode_var,
                    command=lambda: crop_cb.state(["disabled"])).pack(side="left", padx=12)
    crop_cb = ttk.Checkbutton(mode_box, text="中心裁剪(仅等比例模式生效)", variable=crop_var)
    crop_cb.pack(side="left", padx=12)

    # 操作按钮
    btn_box = ttk.Frame(main)
    btn_box.grid(row=4, column=0, columnspan=3, sticky="w", pady=6)

    # 进度日志
    text = scrolledtext.ScrolledText(main, height=18, state="disabled")
    text.grid(row=5, column=0, columnspan=3, sticky="nsew", pady=4)
    main.rowconfigure(5, weight=1)
    main.columnconfigure(1, weight=1)

    status_var = tk.StringVar(value="就绪")
    ttk.Label(main, textvariable=status_var).grid(row=6, column=0, columnspan=3, sticky="w")

    def log(msg):
        text.configure(state="normal")
        text.insert("end", msg + "\n")
        text.see("end")
        text.configure(state="disabled")

    def worker(in_dir, out_dir, w, h, mode, crop):
        try:
            rows, skipped = batch_process(
                in_dir, out_dir, w, h, mode, crop,
                progress_cb=lambda m: msg_q.put(("log", m)))
            log_path = write_log_csv(rows, out_dir)
            msg_q.put(("done", (len(rows), len(skipped), str(log_path))))
        except Exception as exc:
            msg_q.put(("error", str(exc)))

    def poll_queue():
        try:
            while True:
                kind, data = msg_q.get_nowait()
                if kind == "log":
                    log(data)
                elif kind == "done":
                    ok, bad, log_path = data
                    log(f"全部完成: 成功 {ok} 张, 跳过 {bad} 张")
                    log(f"日志文件: {log_path}")
                    status_var.set(f"完成: 成功 {ok} 张, 跳过 {bad} 张")
                    start_btn.configure(state="normal")
                elif kind == "error":
                    log(f"处理失败: {data}")
                    messagebox.showerror(APP_TITLE, f"处理失败:\n{data}")
                    status_var.set("失败")
                    start_btn.configure(state="normal")
        except queue.Empty:
            pass
        root.after(100, poll_queue)

    def start():
        in_dir, out_dir = in_var.get().strip(), out_var.get().strip()
        if not in_dir or not Path(in_dir).is_dir():
            messagebox.showwarning(APP_TITLE, "请选择有效的输入文件夹")
            return
        if not out_dir:
            messagebox.showwarning(APP_TITLE, "请选择输出文件夹")
            return
        try:
            w, h = int(w_var.get()), int(h_var.get())
            if w <= 0 or h <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(APP_TITLE, "目标宽/高必须为正整数")
            return
        if Path(in_dir).resolve() == Path(out_dir).resolve():
            messagebox.showerror(APP_TITLE, "输出文件夹不能与输入文件夹相同(禁止覆盖原图)")
            return
        start_btn.configure(state="disabled")
        status_var.set("处理中...")
        mode_name = "等比例缩放" if mode_var.get() == MODE_RATIO else "强制拉伸缩放"
        crop_on = crop_var.get() and mode_var.get() == MODE_RATIO
        log(f"开始处理: {in_dir} -> {out_dir}")
        log(f"参数: {w}x{h} | {mode_name}{' + 中心裁剪' if crop_on else ''}")
        threading.Thread(target=worker,
                         args=(in_dir, out_dir, w, h, mode_var.get(), crop_var.get()),
                         daemon=True).start()

    start_btn = ttk.Button(btn_box, text="开始处理", command=start)
    start_btn.pack(side="left")
    ttk.Button(btn_box, text="清空日志",
               command=lambda: text.delete("1.0", "end")).pack(side="left", padx=8)

    root.after(100, poll_queue)
    root.mainloop()


def main():
    # CLI 输出统一为 UTF-8, 便于 subprocess 捕获(旧式 GBK 控制台可能显示乱码, 不影响文件与日志)
    for stream in (sys.stdout, sys.stderr):
        if stream and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    if len(sys.argv) > 1:
        try:
            sys.exit(run_cli(sys.argv[1:]))
        except Exception as exc:
            safe_print(f"错误: {exc}")
            sys.exit(1)
    build_gui()


if __name__ == "__main__":
    main()
