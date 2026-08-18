# -*- coding: utf-8 -*-
"""镜头景深与视场计算器: GUI + CLI 一体, 仅用 Python 内置库 (tkinter/csv/math 等)。

GUI:  直接运行  python dof_calculator.py   (或双击 exe)
CLI:  带参数运行, 结果打印到 stdout, 可供 subprocess 调用
记录: 每次计算自动追加同目录 dof_records.csv (utf-8-sig, Excel 打开中文不乱码)
"""
import argparse
import csv
import math
import os
import sys
from datetime import datetime

APP_NAME = "镜头景深与视场计算器"
CSV_NAME = "dof_records.csv"
CSV_HEADER = ["时间戳", "焦距(mm)", "F数", "传感器宽(mm)", "传感器高(mm)",
              "工作距离(mm)", "弥散圆(mm)", "近景深(mm)", "远景深(mm)",
              "总景深(mm)", "视场宽(mm)", "视场高(mm)"]

L_FOCAL = "焦距(mm)"
L_FN = "F数光圈"
L_SW = "传感器宽度(mm)"
L_SH = "传感器高度(mm)"
L_WD = "工作距离(mm)"
L_COC = "弥散圆直径(µm, 留空=传感器对角线/1500)"


def csv_path():
    """CSV 记录路径: exe 同目录 / 脚本同目录。"""
    base = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
            else os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, CSV_NAME)


def calc_dof(focal, fnumber, sw, sh, wd, coc_um=None):
    """标准景深几何光学公式 + 近轴视场公式 (单位: mm)。

    弥散圆 c: 未指定时取 传感器对角线 / 1500。
    近景深 Dn = s*f^2 / (f^2 + N*c*(s-f))
    远景深 Df = s*f^2 / (f^2 - N*c*(s-f)), 分母 <= 0 时远景深为无穷
    物方视场 = 传感器尺寸 * 工作距离 / 焦距  (工作距离远大于焦距时成立)
    返回 dict: near/far/dof/fov_w/fov_h/coc/hyperfocal
    """
    if min(focal, fnumber, sw, sh, wd) <= 0:
        raise ValueError("焦距/F数/传感器尺寸/工作距离必须为正数")
    if wd <= focal:
        raise ValueError("工作距离必须大于焦距(否则不成实像)")
    if coc_um is not None and coc_um <= 0:
        raise ValueError("弥散圆直径必须为正数")

    coc = coc_um / 1000.0 if coc_um is not None else math.hypot(sw, sh) / 1500.0
    f2 = focal * focal
    k = fnumber * coc * (wd - focal)          # N*c*(s-f)

    near = wd * f2 / (f2 + k)
    denom = f2 - k
    far = float("inf") if denom <= 0 else wd * f2 / denom
    dof = far - near

    fov_w = sw * wd / focal
    fov_h = sh * wd / focal
    hyperfocal = f2 / (fnumber * coc) + focal
    return {"near": near, "far": far, "dof": dof, "fov_w": fov_w,
            "fov_h": fov_h, "coc": coc, "hyperfocal": hyperfocal}


def fmt(v):
    return "∞" if math.isinf(v) else f"{v:.3f}"


def make_row(ts, focal, fnumber, sw, sh, wd, r):
    return [ts, f"{focal:g}", f"{fnumber:g}", f"{sw:g}", f"{sh:g}", f"{wd:g}",
            f"{r['coc']:.6f}", fmt(r["near"]), fmt(r["far"]), fmt(r["dof"]),
            fmt(r["fov_w"]), fmt(r["fov_h"])]


def append_record(row):
    """追加一行记录; 文件不存在或为空时先写表头。返回 CSV 路径。"""
    path = csv_path()
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    try:
        with open(path, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new:
                w.writerow(CSV_HEADER)
            w.writerow(row)
    except OSError as e:
        raise RuntimeError(f"CSV 记录失败: {e}")
    return path


# ---------------------------------------------------------------- GUI ----
def run_gui():
    import tkinter as tk
    from tkinter import ttk, messagebox

    root = tk.Tk()
    root.title(APP_NAME)
    root.resizable(False, False)

    frm = ttk.Frame(root, padding=12)
    frm.grid(row=0, column=0, sticky="nsew")

    # 输入区
    specs = [(L_FOCAL, "25"), (L_FN, "2.8"), (L_SW, "8.8"),
             (L_SH, "6.6"), (L_WD, "500"), (L_COC, "")]
    entries = {}
    for i, (label, default) in enumerate(specs):
        ttk.Label(frm, text=label).grid(row=i, column=0, sticky="e", padx=(0, 8), pady=3)
        var = tk.StringVar(value=default)
        ttk.Entry(frm, textvariable=var, width=20).grid(row=i, column=1, sticky="w", pady=3)
        entries[label] = var

    # 结果区
    out = ttk.LabelFrame(frm, text="计算结果", padding=10)
    out.grid(row=0, column=2, rowspan=len(specs), sticky="n", padx=(18, 0))
    out_vars = {}
    for i, name in enumerate(["近景深", "远景深", "总景深", "物方视场宽度", "物方视场高度"]):
        ttk.Label(out, text=name + ":").grid(row=i, column=0, sticky="e", pady=3)
        var = tk.StringVar(value="--")
        ttk.Label(out, textvariable=var, width=12, font=("Microsoft YaHei", 11, "bold"),
                  foreground="#0066cc").grid(row=i, column=1, sticky="w", padx=(8, 0), pady=3)
        out_vars[name] = var
    ref_var = tk.StringVar(value="")
    ttk.Label(out, textvariable=ref_var, foreground="#666666", wraplength=280,
              justify="left").grid(row=5, column=0, columnspan=2, sticky="w", pady=(8, 0))

    # 历史记录区
    rec = ttk.LabelFrame(root, text="历史记录", padding=8)
    rec.grid(row=1, column=0, sticky="nsew", padx=12, pady=(4, 6))
    disp = ["时间戳", "焦距", "F数", "工作距离", "近景深", "远景深", "总景深", "视场宽", "视场高"]
    IDX = [0, 1, 2, 5, 7, 8, 9, 10, 11]
    tree = ttk.Treeview(rec, columns=[f"c{i}" for i in range(len(disp))],
                        show="headings", height=8)
    for i, c in enumerate(disp):
        tree.heading(f"c{i}", text=c)
        tree.column(f"c{i}", width=86, anchor="center", stretch=False)
    ysb = ttk.Scrollbar(rec, orient="vertical", command=tree.yview)
    xsb = ttk.Scrollbar(rec, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
    tree.grid(row=0, column=0, sticky="nsew")
    ysb.grid(row=0, column=1, sticky="ns")
    xsb.grid(row=1, column=0, sticky="ew")

    status_var = tk.StringVar(value="")
    ttk.Label(frm, textvariable=status_var, foreground="#888888").grid(
        row=len(specs) + 1, column=0, columnspan=3, sticky="w", pady=(4, 0))

    # 事件处理
    def load_records():
        if not os.path.exists(csv_path()):
            return
        try:
            with open(csv_path(), newline="", encoding="utf-8-sig") as f:
                for row in csv.reader(f):
                    if len(row) >= 12 and row[0] != "时间戳":
                        tree.insert("", "end", values=[row[i] for i in IDX])
        except OSError:
            pass

    def parse(label):
        s = entries[label].get().strip()
        try:
            return float(s)
        except ValueError:
            raise ValueError(f"「{label}」不是有效数字: {s!r}")

    def on_calc():
        try:
            focal, fn = parse(L_FOCAL), parse(L_FN)
            sw, sh, wd = parse(L_SW), parse(L_SH), parse(L_WD)
            coc_s = entries[L_COC].get().strip()
            coc = None
            if coc_s:
                try:
                    coc = float(coc_s)
                except ValueError:
                    raise ValueError("「弥散圆直径」不是有效数字")
            r = calc_dof(focal, fn, sw, sh, wd, coc)
        except ValueError as e:
            messagebox.showerror("输入错误", str(e))
            return
        out_vars["近景深"].set(fmt(r["near"]))
        out_vars["远景深"].set(fmt(r["far"]))
        out_vars["总景深"].set(fmt(r["dof"]))
        out_vars["物方视场宽度"].set(fmt(r["fov_w"]))
        out_vars["物方视场高度"].set(fmt(r["fov_h"]))
        ref_var.set(f"弥散圆: {r['coc'] * 1000:.2f} µm   超焦距: {fmt(r['hyperfocal'])} mm")
        row = make_row(datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       focal, fn, sw, sh, wd, r)
        try:
            path = append_record(row)
        except RuntimeError as e:
            messagebox.showerror("记录失败", str(e))
            return
        tree.insert("", 0, values=[row[i] for i in IDX])
        status_var.set(f"计算完成, 已追加记录: {path}")

    def on_clear():
        if not messagebox.askyesno("确认", "确定清空全部记录(CSV 将被重置)?"):
            return
        try:
            with open(csv_path(), "w", newline="", encoding="utf-8-sig") as f:
                csv.writer(f).writerow(CSV_HEADER)
        except OSError as e:
            messagebox.showerror("清空失败", str(e))
            return
        for iid in tree.get_children():
            tree.delete(iid)
        status_var.set("记录已清空")

    # 按钮区
    btn_frm = ttk.Frame(frm)
    btn_frm.grid(row=len(specs), column=0, columnspan=2, sticky="w", pady=(10, 0))
    ttk.Button(btn_frm, text="开始计算", command=on_calc, width=14).grid(row=0, column=0, padx=(0, 8))
    ttk.Button(btn_frm, text="清空记录", command=on_clear, width=14).grid(row=0, column=1)

    load_records()
    root.bind("<Return>", lambda e: on_calc())
    root.mainloop()


# ---------------------------------------------------------------- CLI ----
def build_parser():
    p = argparse.ArgumentParser(
        prog="dof_calculator", description=f"{APP_NAME} - CLI 模式",
        epilog="不带任何参数时启动 GUI。")
    p.add_argument("--focal", type=float, required=True, help="焦距 (mm)")
    p.add_argument("--fnumber", type=float, required=True, help="F 数光圈, 如 2.8")
    p.add_argument("--sw", type=float, required=True, help="传感器宽度 (mm)")
    p.add_argument("--sh", type=float, required=True, help="传感器高度 (mm)")
    p.add_argument("--wd", type=float, required=True, help="工作距离 (mm)")
    p.add_argument("--coc", type=float, default=None,
                   help="弥散圆直径 (µm), 默认 传感器对角线/1500")
    return p


def run_cli(args):
    try:
        r = calc_dof(args.focal, args.fnumber, args.sw, args.sh, args.wd, args.coc)
    except ValueError as e:
        print(f"参数错误: {e}", file=sys.stderr)
        return 2
    print(f"近景深(mm): {r['near']:.3f}")
    print(f"远景深(mm): {fmt(r['far'])}")
    print(f"总景深(mm): {fmt(r['dof'])}")
    print(f"物方视场宽度(mm): {r['fov_w']:.3f}")
    print(f"物方视场高度(mm): {r['fov_h']:.3f}")
    print(f"弥散圆直径(mm): {r['coc']:.6f}")
    print(f"超焦距(mm): {r['hyperfocal']:.3f}")
    row = make_row(datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                   args.focal, args.fnumber, args.sw, args.sh, args.wd, r)
    try:
        print(f"CSV记录: {append_record(row)}")
    except RuntimeError as e:
        print(f"警告: {e}", file=sys.stderr)
    return 0


def _force_utf8_for_pipes():
    """管道/重定向输出用 UTF-8, 便于 subprocess 捕获中文; 控制台保持本机编码。"""
    for s in (sys.stdout, sys.stderr):
        if s is None:
            continue
        try:
            if not s.isatty():
                s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv:  # 带参数 -> CLI 模式
        _force_utf8_for_pipes()
        sys.exit(run_cli(build_parser().parse_args(argv)))
    run_gui()  # 无参数 -> GUI 模式


if __name__ == "__main__":
    main()
