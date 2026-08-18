# -*- coding: utf-8 -*-
"""
光斑图像质量分析工具（光电器件装配质检）
- GUI模式: python spot_analyzer.py
- CLI模式: python spot_analyzer.py --cli <图片路径> [选项]     (可直接传图片路径)
依赖: opencv-python, pandas（tkinter 为 Python 内置库）
仅读取本地图片文件，不调用摄像头。
"""
import argparse
import base64
import math
import os
import sys
from datetime import datetime

import cv2
import numpy as np
import pandas as pd

APP_NAME = '光斑图像质量分析工具'
CSV_COLUMNS = ['文件名', '光斑中心X', '光斑中心Y', '等效直径', '圆度',
               '偏心偏移', '判定结果', '输出图片路径', '时间戳']


def app_dir():
    """程序所在目录（PyInstaller打包成EXE后取EXE所在目录）"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


DEFAULT_CSV = os.path.join(app_dir(), 'detection_report.csv')
DEFAULT_OUT_DIR = os.path.join(app_dir(), 'outputs')


# ---------------- 图像读写（兼容中文路径） ----------------
def imread_cn(path):
    """cv2.imread不支持中文路径，改用 np.fromfile + imdecode"""
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError:
        raise RuntimeError('文件不存在或无法访问: %s' % path)
    if data.size == 0:
        raise RuntimeError('文件为空: %s' % path)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError('无法解码图片（请使用 png/jpg/bmp 等常见格式）: %s' % path)
    return img


def imwrite_cn(path, img):
    ext = os.path.splitext(path)[1].lower() or '.png'
    ok, buf = cv2.imencode(ext, img)
    if not ok:
        raise RuntimeError('图片编码失败: %s' % path)
    with open(path, 'wb') as f:
        f.write(buf.tobytes())


# ---------------- 核心分析 ----------------
def _largest_contour(gray):
    """Otsu二值化 + 形态学去噪，返回最大轮廓；亮斑/暗斑自动适应"""
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    _, binary = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    cnt = max(contours, key=cv2.contourArea)
    # 判断最大连通域是亮斑还是暗斑：内部平均灰度低于外部则反转为暗斑
    mask = np.zeros_like(gray)
    cv2.drawContours(mask, [cnt], -1, 255, -1)
    inside = float(gray[mask > 0].mean())
    outside = float(gray[mask == 0].mean()) if (mask == 0).any() else 255.0
    if inside < outside:
        binary = 255 - binary
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None
        cnt = max(contours, key=cv2.contourArea)
    return cnt


def analyze_spot(img_bgr, min_roundness=0.85, max_offset_px=50.0):
    """分析光斑，返回 (result, 标注图)。失败抛 RuntimeError"""
    h, w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    cnt = _largest_contour(gray)
    if cnt is None:
        raise RuntimeError('未检测到光斑轮廓：请保证光斑与背景亮度差异明显、光斑占画面比例适中')
    area = cv2.contourArea(cnt)
    if area < 30:
        raise RuntimeError('光斑区域过小(%.0f px^2)，疑似噪点' % area)
    if area > h * w * 0.95:
        raise RuntimeError('检测区域几乎占满画面，请确认图片中存在独立光斑')

    # 光斑中心（灰度重心）
    m = cv2.moments(cnt)
    if m['m00'] == 0:
        raise RuntimeError('轮廓面积为零，无法计算中心')
    cx, cy = m['m10'] / m['m00'], m['m01'] / m['m00']

    # 等效直径
    diam = 2.0 * math.sqrt(area / math.pi)

    # 椭圆拟合 -> 圆度（短轴/长轴，越接近1越圆）
    try:
        (ex, ey), (a1, a2), angle = cv2.fitEllipse(cnt)
    except cv2.error:
        (ex, ey), (w_r, h_r), angle = cv2.minAreaRect(cnt)
        a1, a2 = w_r, h_r
    # fitEllipse/minAreaRect 返回的长短轴顺序不保证，显式取大/小
    major, minor = max(a1, a2), min(a1, a2)
    roundness = minor / major if major > 0 else 0.0

    # 画面中心与偏心偏移
    icx, icy = w / 2.0, h / 2.0
    offset = math.hypot(cx - icx, cy - icy)

    # 判定
    problems = []
    if roundness < min_roundness:
        problems.append('圆度不良')
    if offset > max_offset_px:
        problems.append('偏心超差')
    verdict = '合格' if not problems else '/'.join(problems)

    # 标注图：轮廓(绿)、拟合椭圆(红)、中心连线(蓝)、光斑中心(绿点)、画面中心(红十字)
    annotated = img_bgr.copy()
    cv2.drawContours(annotated, [cnt], -1, (0, 255, 0), 2)
    cv2.ellipse(annotated,
                ((int(round(ex)), int(round(ey))),
                 (int(round(major)), int(round(minor))), angle),
                (0, 0, 255), 2)
    cv2.line(annotated, (int(round(cx)), int(round(cy))), (int(icx), int(icy)),
             (255, 0, 0), 1, cv2.LINE_AA)
    cv2.circle(annotated, (int(round(cx)), int(round(cy))), 5, (0, 255, 0), -1)
    cv2.drawMarker(annotated, (int(icx), int(icy)), (0, 0, 255),
                   cv2.MARKER_CROSS, 30, 2)
    # cv2不支持中文渲染，图上文字用ASCII
    label = 'D=%.1f R=%.3f Off=%.1f %s' % (diam, roundness, offset,
                                           'OK' if verdict == '合格' else 'NG')
    cv2.putText(annotated, label, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                (0, 255, 255), 2)

    result = {'cx': round(cx, 1), 'cy': round(cy, 1), 'diam': round(diam, 1),
              'roundness': round(roundness, 4), 'offset': round(offset, 1),
              'verdict': verdict}
    return result, annotated


def append_csv(record, csv_path):
    """追加一条记录到CSV；兼容已存在的 utf-8-sig/gbk 报告"""
    row = {'文件名': record['file'], '光斑中心X': record['cx'],
           '光斑中心Y': record['cy'], '等效直径': record['diam'],
           '圆度': record['roundness'], '偏心偏移': record['offset'],
           '判定结果': record['verdict'], '输出图片路径': record['out_img'],
           '时间戳': record['time']}
    df_new = pd.DataFrame([row])
    if os.path.exists(csv_path):
        try:
            df_old = pd.read_csv(csv_path, encoding='utf-8-sig')
        except UnicodeDecodeError:
            try:
                df_old = pd.read_csv(csv_path, encoding='gbk')
            except Exception:
                df_old = pd.DataFrame(columns=CSV_COLUMNS)
        df = pd.concat([df_old, df_new], ignore_index=True)
    else:
        df = df_new
    df.to_csv(csv_path, index=False, encoding='utf-8-sig')


def run_analysis(path, min_roundness=0.85, max_offset_px=50.0,
                 csv_path=DEFAULT_CSV, out_dir=DEFAULT_OUT_DIR, save_img=True):
    """完整流程：读图 -> 分析 -> 存标注图 -> 写CSV，返回结果dict"""
    img = imread_cn(path)
    result, annotated = analyze_spot(img, min_roundness, max_offset_px)
    out_path = ''
    if save_img:
        os.makedirs(out_dir, exist_ok=True)
        base = os.path.splitext(os.path.basename(path))[0]
        out_path = os.path.abspath(os.path.join(out_dir, base + '_标注.png'))
        imwrite_cn(out_path, annotated)
    result.update({'file': os.path.basename(path), 'out_img': out_path,
                   'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')})
    append_csv(result, csv_path)
    return result


# ---------------- CLI ----------------
def cli_main(argv=None):
    if sys.stdout is None:  # 窗口版EXE无控制台时的兜底
        sys.stdout = open(os.devnull, 'w')
    if sys.stderr is None:
        sys.stderr = open(os.devnull, 'w')
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    parser = argparse.ArgumentParser(description='光斑图像质量分析 CLI（供 subprocess 调用）')
    parser.add_argument('image', help='图片文件路径（支持中文路径）')
    parser.add_argument('--csv', default=DEFAULT_CSV, help='CSV报告路径（默认: 程序目录/detection_report.csv）')
    parser.add_argument('--out-dir', default=DEFAULT_OUT_DIR, help='标注图输出目录（默认: 程序目录/outputs）')
    parser.add_argument('--min-roundness', type=float, default=0.85, help='圆度下限0~1，越接近1越圆（默认0.85）')
    parser.add_argument('--max-offset', type=float, default=50.0, help='偏心偏移最大允许值，单位像素（默认50）')
    parser.add_argument('--no-save-img', action='store_true', help='不保存标注图片')
    parser.add_argument('--fail-on-ng', action='store_true', help='判定不合格时退出码返回1（默认完成分析即返回0）')
    args = parser.parse_args(argv)
    try:
        result = run_analysis(args.image, args.min_roundness, args.max_offset,
                              csv_path=args.csv, out_dir=args.out_dir,
                              save_img=not args.no_save_img)
    except Exception as e:
        print('ERROR: %s' % e, file=sys.stderr)
        return 2
    print('VERDICT: %s' % result['verdict'])
    print('CENTER: (%.1f, %.1f)' % (result['cx'], result['cy']))
    print('DIAMETER: %.1f px' % result['diam'])
    print('ROUNDNESS: %.4f' % result['roundness'])
    print('OFFSET: %.1f px' % result['offset'])
    print('OUT_IMAGE: %s' % (result['out_img'] or '-'))
    print('CSV: %s' % os.path.abspath(args.csv))
    print('判定结果: %s；中心(%.1f, %.1f)；直径%.1f px；圆度%.4f；偏心%.1f px'
          % (result['verdict'], result['cx'], result['cy'], result['diam'],
             result['roundness'], result['offset']))
    if args.fail_on_ng and result['verdict'] != '合格':
        return 1
    return 0


# ---------------- GUI ----------------
import tkinter as tk
from tkinter import filedialog, messagebox


class SpotGUI:
    CANVAS_W, CANVAS_H = 880, 560

    def __init__(self, root):
        self.root = root
        root.title(APP_NAME)
        root.geometry('960x780')
        self.image_path = None
        self.orig_bgr = None
        self.annotated_bgr = None
        self.last_result = None
        self._tk_img = None
        self._build_ui()

    def _build_ui(self):
        bar = tk.Frame(self.root)
        bar.pack(side='top', fill='x', padx=8, pady=6)
        tk.Button(bar, text='打开图片', width=12, command=self.open_image).pack(side='left')
        tk.Button(bar, text='执行光斑分析', width=12, command=self.analyze).pack(side='left', padx=(8, 0))
        tk.Button(bar, text='保存结果', width=12, command=self.save_result).pack(side='left', padx=(8, 0))
        tk.Label(bar, text='圆度下限(0~1):').pack(side='left', padx=(24, 2))
        self.var_min_r = tk.StringVar(value='0.85')
        tk.Entry(bar, textvariable=self.var_min_r, width=6).pack(side='left')
        tk.Label(bar, text='偏心偏移上限(px):').pack(side='left', padx=(12, 2))
        self.var_max_off = tk.StringVar(value='50')
        tk.Entry(bar, textvariable=self.var_max_off, width=6).pack(side='left')

        self.canvas = tk.Canvas(self.root, width=self.CANVAS_W, height=self.CANVAS_H, bg='#222222')
        self.canvas.pack(fill='both', expand=True, padx=8, pady=4)
        self.canvas.create_text(self.CANVAS_W // 2, self.CANVAS_H // 2,
                                text='未加载图片\n点击【打开图片】选择光斑照片',
                                fill='#888888', font=('微软雅黑', 15), justify='center')

        self.txt = tk.Text(self.root, height=9, state='disabled', font=('Consolas', 10))
        self.txt.tag_configure('ok', foreground='#0a8a0a')
        self.txt.tag_configure('ng', foreground='#cc0000')
        self.txt.pack(fill='x', padx=8, pady=(0, 2))

        self.status = tk.StringVar(value='请打开一张光斑图片（手机手电筒拍摄或绘图软件绘制均可）')
        tk.Label(self.root, textvariable=self.status, anchor='w',
                 relief='sunken', bd=1).pack(fill='x', side='bottom')

    def _bgr_to_photo(self, img):
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        for ext in ('.png', '.ppm'):  # Tk 8.6 原生支持 PNG/PPM 的 base64 数据
            ok, buf = cv2.imencode(ext, rgb)
            if not ok:
                continue
            try:
                return tk.PhotoImage(data=base64.b64encode(buf.tobytes()).decode('ascii'))
            except tk.TclError:
                continue
        raise RuntimeError('无法在界面中显示图片')

    def _show_image(self, img):
        h, w = img.shape[:2]
        scale = min(self.CANVAS_W / w, self.CANVAS_H / h, 1.0)
        if scale < 1.0:
            img = cv2.resize(img, (int(w * scale), int(h * scale)),
                             interpolation=cv2.INTER_AREA)
        self._tk_img = self._bgr_to_photo(img)
        self.canvas.delete('all')
        self.canvas.create_image(self.CANVAS_W // 2, self.CANVAS_H // 2,
                                 image=self._tk_img, anchor='center')

    def _set_result(self, text, verdict):
        self.txt.configure(state='normal')
        self.txt.delete('1.0', 'end')
        for line in text.split('\n'):
            if line.startswith('判定结果'):
                tag = 'ok' if verdict == '合格' else 'ng'
                self.txt.insert('end', line + '\n', tag)
            else:
                self.txt.insert('end', line + '\n')
        self.txt.configure(state='disabled')

    def open_image(self):
        path = filedialog.askopenfilename(
            title='选择光斑图片',
            filetypes=[('图片文件', '*.png *.jpg *.jpeg *.bmp *.tif *.tiff'), ('所有文件', '*.*')])
        if not path:
            return
        try:
            self.orig_bgr = imread_cn(path)
        except Exception as e:
            messagebox.showerror('打开失败', str(e))
            return
        self.image_path = path
        self.annotated_bgr = None
        self.last_result = None
        self._show_image(self.orig_bgr)
        self._set_result('已打开图片，点击【执行光斑分析】开始检测。', '')
        self.status.set('已打开: %s' % path)

    def _read_thresholds(self):
        try:
            min_r = float(self.var_min_r.get())
            max_off = float(self.var_max_off.get())
        except ValueError:
            raise ValueError('圆度下限 / 偏心偏移上限必须为数字')
        if not 0 < min_r <= 1:
            raise ValueError('圆度下限应在 (0, 1] 区间内')
        if max_off < 0:
            raise ValueError('偏心偏移上限不能为负数')
        return min_r, max_off

    def analyze(self):
        if self.image_path is None:
            messagebox.showwarning('提示', '请先打开图片')
            return
        try:
            min_r, max_off = self._read_thresholds()
        except ValueError as e:
            messagebox.showerror('参数错误', str(e))
            return
        try:
            result = run_analysis(self.image_path, min_r, max_off,
                                  csv_path=DEFAULT_CSV, out_dir=DEFAULT_OUT_DIR)
            self.annotated_bgr = imread_cn(result['out_img'])
        except Exception as e:
            messagebox.showerror('分析失败', str(e))
            return
        self.last_result = result
        self._show_image(self.annotated_bgr)
        h, w = self.orig_bgr.shape[:2]
        text = ('文件名: %s\n'
                '光斑中心: (%.1f, %.1f) px    图像画面中心: (%.1f, %.1f) px\n'
                '等效直径: %.1f px\n'
                '圆度: %.4f（下限 %.3f）\n'
                '偏心偏移: %.1f px（上限 %.1f px，占画面对角线 %.1f%%）\n'
                '判定结果: %s\n'
                '输出图片: %s\n'
                'CSV报告: %s') % (
            result['file'], result['cx'], result['cy'], w / 2.0, h / 2.0,
            result['diam'], result['roundness'], min_r,
            result['offset'], max_off, result['offset'] / math.hypot(w, h) * 100,
            result['verdict'], result['out_img'], DEFAULT_CSV)
        self._set_result(text, result['verdict'])
        self.status.set('检测完成，记录已追加: %s' % DEFAULT_CSV)

    def save_result(self):
        if self.annotated_bgr is None:
            messagebox.showwarning('提示', '请先执行光斑分析')
            return
        path = filedialog.asksaveasfilename(
            title='保存标注结果图', defaultextension='.png',
            initialfile=os.path.splitext(os.path.basename(self.image_path))[0] + '_标注',
            filetypes=[('PNG图片', '*.png'), ('JPEG图片', '*.jpg')])
        if not path:
            return
        try:
            imwrite_cn(path, self.annotated_bgr)
        except Exception as e:
            messagebox.showerror('保存失败', str(e))
            return
        messagebox.showinfo('保存成功', '已保存到:\n%s' % path)


def main():
    argv = sys.argv[1:]
    if '--cli' in argv or '--help' in argv or '-h' in argv:
        if '--cli' in argv:
            argv.remove('--cli')
        sys.exit(cli_main(argv))
    if argv and os.path.isfile(argv[0]):  # 直接传图片路径也按CLI处理
        sys.exit(cli_main(argv))
    if argv:
        print('GUI模式不接收参数。CLI用法: python spot_analyzer.py --cli <图片路径> [选项]',
              file=sys.stderr)
        sys.exit(2)
    root = tk.Tk()
    SpotGUI(root)
    root.mainloop()


if __name__ == '__main__':
    main()
