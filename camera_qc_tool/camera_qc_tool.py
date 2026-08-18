# -*- coding: utf-8 -*-
"""
摄像头智能聚焦识别质检软件
--------------------------
tkinter GUI + CLI 双模式:
  1. 摄像头实时预览 / 开始采集 / 停止 / 保存截图 / 执行检测
  2. 清晰度: 拉普拉斯方差锐度评分, 阈值判定 对焦正常/虚焦模糊
  3. OCR:   pytesseract 识别产品序列号
  4. 瑕疵: 暗点连通域统计, 数量超阈值判不良
  5. 报告: 每次检测追加 CSV (utf-8-sig, Excel 打开无乱码)
  6. CLI:  带图片路径参数启动即命令行模式, 输出 JSON + CSV, 供 subprocess 调用

用法:
  GUI : python camera_qc_tool.py
  CLI : python camera_qc_tool.py <图片路径> [选项]

外部依赖: Tesseract OCR 需单独安装 (https://github.com/UB-Mannheim/tesseract/wiki)
"""
import argparse
import json
import logging
import os
import sys
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

try:
    import pytesseract
except ImportError:
    pytesseract = None

# Windows 控制台 UTF-8 输出, 避免中文乱码
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, 'reconfigure'):
        try:
            _stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass


def app_dir() -> Path:
    """程序数据根目录, 兼容 PyInstaller 冻结环境"""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE_DIR = app_dir()
REPORT_CSV = BASE_DIR / 'reports' / 'detection_report.csv'
SHOT_DIR = BASE_DIR / 'screenshots'
LOG_FILE = BASE_DIR / 'logs' / 'qc.log'

CSV_COLUMNS = ['时间戳', '清晰度分数', '识别编号', '瑕疵点数', '判定结果', '截图保存路径']

TESSERACT_DEFAULT_PATHS = (
    r'C:\Program Files\Tesseract-OCR\tesseract.exe',
    r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
)


def setup_logging():
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    handlers = [logging.FileHandler(LOG_FILE, encoding='utf-8')]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s [%(levelname)s] %(message)s',
                        handlers=handlers)


def configure_tesseract(custom_path=''):
    """定位 tesseract.exe: 自定义路径 > 默认安装路径 > 环境变量/PATH"""
    if pytesseract is None:
        return False
    candidates = [custom_path] if custom_path else []
    candidates += list(TESSERACT_DEFAULT_PATHS)
    for p in candidates:
        if p and Path(p).is_file():
            pytesseract.pytesseract.tesseract_cmd = p
            return True
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def imwrite_unicode(path, img):
    """imwrite 中文路径兼容写法 (imencode + tofile)"""
    path = Path(path)
    ext = path.suffix if path.suffix else '.jpg'
    ok, buf = cv2.imencode(ext, img)
    if not ok:
        raise IOError(f'图像编码失败: {path}')
    buf.tofile(str(path))


@dataclass
class InspectConfig:
    """检测参数"""
    sharpness_threshold: float = 60.0    # 清晰度阈值, 低于视为虚焦
    defect_count_threshold: int = 5      # 瑕疵点数量阈值, 超过判不良
    dark_gray_threshold: int = 60        # 灰度低于该值视为黑点 (0-255)
    defect_min_area: int = 8             # 连通域最小面积(px²), 滤除噪点
    defect_max_area_ratio: float = 0.05  # 连通域占全图面积上限, 排除整幅发黑
    ocr_lang: str = 'eng'                # OCR 语言
    ocr_psm: int = 6                     # 页面分割模式: 6=假设均匀文本块


class ImageInspector:
    """图像质检核心算法: 清晰度 / OCR / 瑕疵"""

    @staticmethod
    def sharpness(gray: np.ndarray) -> float:
        """拉普拉斯方差锐度分数, 越高越清晰"""
        return float(cv2.Laplacian(gray, cv2.CV_64F).var())

    @staticmethod
    def detect_defects(gray, cfg: InspectConfig):
        """黑点脏污检测, 返回 [(cx, cy, 半径, 面积), ...]"""
        _, binary = cv2.threshold(gray, cfg.dark_gray_threshold, 255, cv2.THRESH_BINARY_INV)
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        num, labels, stats, centroids = cv2.connectedComponentsWithStats(binary, 8)
        h, w = gray.shape[:2]
        max_area = max(cfg.defect_min_area, int(h * w * cfg.defect_max_area_ratio))
        spots = []
        for i in range(1, num):
            x, y, bw, bh, area = stats[i]
            if cfg.defect_min_area <= area <= max_area:
                cx, cy = centroids[i]
                spots.append((int(cx), int(cy), int(max(bw, bh) / 2) + 2, int(area)))
        return spots

    @staticmethod
    def ocr(frame, cfg: InspectConfig) -> str:
        """序列号 OCR: 放大 + 高斯去噪 + Otsu 二值化后识别"""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        gray = cv2.GaussianBlur(gray, (3, 3), 0)
        _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        text = pytesseract.image_to_string(th, lang=cfg.ocr_lang,
                                           config=f'--oem 3 --psm {cfg.ocr_psm}')
        return ' '.join(text.split())

    @staticmethod
    def annotate(frame, spots, score, ocr_text, verdict_en):
        """叠加瑕疵圈与结果文字 (OpenCV 不支持中文, 标注用英文)"""
        ann = frame.copy()
        for cx, cy, r, _ in spots:
            cv2.circle(ann, (cx, cy), r, (0, 0, 255), 2)
        lines = (f'Score: {score:.1f}',
                 f'Defects: {len(spots)}',
                 f'OCR: {ocr_text[:40]}',
                 f'Result: {verdict_en}')
        color = (0, 165, 0) if verdict_en == 'PASS' else (0, 0, 255)
        for i, line in enumerate(lines):
            cv2.putText(ann, line, (12, 34 + i * 34), cv2.FONT_HERSHEY_SIMPLEX,
                        0.9, color, 2, cv2.LINE_AA)
        return ann


def inspect_frame(frame, cfg: InspectConfig, save_dir=None) -> dict:
    """对单帧执行完整检测, 返回结果字典(含标注图与截图路径)"""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    score = ImageInspector.sharpness(gray)
    spots = ImageInspector.detect_defects(gray, cfg)
    n_defects = len(spots)

    ocr_text, ocr_ok = '', True
    if pytesseract is None:
        ocr_text, ocr_ok = 'OCR模块未安装', False
    else:
        try:
            ocr_text = ImageInspector.ocr(frame, cfg)
        except Exception as e:
            logging.warning('OCR失败: %s', e)
            ocr_text, ocr_ok = '识别失败', False

    issues = []  # (英文码, 中文名), 用于判定与标注
    if score < cfg.sharpness_threshold:
        issues.append(('Blur', '虚焦'))
    if n_defects > cfg.defect_count_threshold:
        issues.append(('Defect', '瑕疵超限'))
    if ocr_ok and not ocr_text:
        issues.append(('NoSN', '编号缺失'))

    verdict = '合格' if not issues else '不良:' + '+'.join(cn for _, cn in issues)
    verdict_en = 'PASS' if not issues else 'NG:' + '+'.join(code for code, _ in issues)

    shot_path = ''
    ann = ImageInspector.annotate(frame, spots, score, ocr_text, verdict_en)
    if save_dir is not None:
        save_dir = Path(save_dir)
        save_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        shot_path = str(save_dir / f'detect_{stamp}_{verdict_en}.jpg')
        imwrite_unicode(shot_path, ann)

    return {
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'score': round(score, 2),
        'focus_label': '对焦正常' if score >= cfg.sharpness_threshold else '虚焦模糊',
        'ocr_text': ocr_text,
        'ocr_ok': ocr_ok,
        'defects': n_defects,
        'defect_label': '合格' if n_defects <= cfg.defect_count_threshold else '超限',
        'verdict': verdict,
        'verdict_en': verdict_en,
        'annotated': ann,
        'screenshot': shot_path,
    }


def record_to_csv(result: dict, csv_path=None):
    """追加一条检测记录到 CSV (utf-8-sig)"""
    csv_path = Path(csv_path or REPORT_CSV)
    row = {c: result.get(k, '') for c, k in zip(
        CSV_COLUMNS, ('timestamp', 'score', 'ocr_text', 'defects', 'verdict', 'screenshot'))}
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df_new = pd.DataFrame([row], columns=CSV_COLUMNS)
    if csv_path.is_file() and csv_path.stat().st_size > 0:
        try:
            df_old = pd.read_csv(csv_path, encoding='utf-8-sig')
            if list(df_old.columns) == CSV_COLUMNS:
                df_new = pd.concat([df_old, df_new], ignore_index=True)
        except Exception as e:
            logging.warning('读取既有CSV失败, 重新创建: %s', e)
    df_new.to_csv(csv_path, index=False, encoding='utf-8-sig')


# ============================== GUI ==============================

def run_gui():
    """启动 tkinter 界面 (延迟导入, CLI 模式不依赖 tkinter/PIL)"""
    import ctypes
    import tkinter as tk
    from tkinter import ttk, messagebox
    from PIL import Image, ImageTk

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    class QCApp(tk.Tk):
        """GUI 主窗口"""

        def __init__(self):
            super().__init__()
            self.title('摄像头智能聚焦识别质检软件')
            self.geometry('1200x760')
            self.minsize(1060, 680)

            self.cap = None
            self.cur_frame = None
            self.annotated_frame = None
            self.busy = False
            self._tk_img = None
            self.ocr_ready = configure_tesseract('')

            # 参数与结果变量
            self.cam_var = tk.StringVar(value='0')
            self.sharp_thr_var = tk.StringVar(value='60')
            self.defect_thr_var = tk.StringVar(value='5')
            self.dark_thr_var = tk.StringVar(value='60')
            self.tess_var = tk.StringVar(value=os.environ.get('TESSERACT_CMD', ''))
            self.score_var = tk.StringVar(value='--')
            self.focus_var = tk.StringVar(value='未检测')
            self.ocr_text_var = tk.StringVar(value='--')
            self.defect_res_var = tk.StringVar(value='--')
            self.verdict_var = tk.StringVar(value='未检测')
            self.show_ann = tk.BooleanVar(value=False)

            self._build_ui()
            self.protocol('WM_DELETE_WINDOW', self._on_close)
            self.after(33, self._video_loop)

        # ---------- 界面 ----------
        def _build_ui(self):
            try:
                ttk.Style().theme_use('vista')
            except Exception:
                pass
            font = ('Microsoft YaHei UI', 10)

            # 顶部按钮栏
            bar = ttk.Frame(self, padding=(8, 6))
            bar.pack(fill='x')
            ttk.Button(bar, text='开始采集', command=self.start_capture).pack(side='left', padx=(0, 6))
            ttk.Button(bar, text='停止采集', command=self.stop_capture).pack(side='left', padx=6)
            ttk.Button(bar, text='保存截图', command=self.save_screenshot).pack(side='left', padx=6)
            ttk.Button(bar, text='执行检测', command=self.run_detection).pack(side='left', padx=6)
            ttk.Checkbutton(bar, text='叠加检测标注', variable=self.show_ann).pack(side='left', padx=12)
            ttk.Label(bar, text='摄像头编号:').pack(side='left')
            ttk.Entry(bar, textvariable=self.cam_var, width=4).pack(side='left', padx=(4, 0))

            # 底部状态栏
            self.status_var = tk.StringVar(value='就绪')
            tk.Label(self, textvariable=self.status_var, anchor='w', bd=1, relief='sunken',
                     font=font, padx=8, pady=3).pack(side='bottom', fill='x')

            # 中部: 左视频 右面板
            main = ttk.Frame(self, padding=(8, 0, 8, 8))
            main.pack(fill='both', expand=True)

            self.video_box = tk.Frame(main, bg='#1e1e1e', width=880, height=560)
            self.video_box.pack_propagate(False)
            self.video_box.pack(side='left', fill='both', expand=True)
            self.video_lbl = tk.Label(self.video_box, bg='#1e1e1e', fg='#9a9a9a',
                                      text='未开始采集\n\n点击「开始采集」打开摄像头',
                                      font=('Microsoft YaHei UI', 15))
            self.video_lbl.pack(expand=True)

            panel = ttk.Frame(main, padding=(12, 0, 0, 0))
            panel.pack(side='right', fill='y')

            # 检测结果
            res = ttk.LabelFrame(panel, text=' 检测结果 ', padding=10)
            res.pack(fill='x', pady=(0, 10))
            self.score_lbl = self._add_result_row(res, 0, '清晰度分数', self.score_var)
            self.focus_lbl = self._add_result_row(res, 1, '对焦状态', self.focus_var)
            self.ocr_lbl = self._add_result_row(res, 2, '识别编号', self.ocr_text_var)
            self.ocr_lbl.configure(wraplength=200, justify='left')
            self.defect_res_lbl = self._add_result_row(res, 3, '瑕疵点数', self.defect_res_var)
            self.verdict_lbl = self._add_result_row(res, 4, '判定结果', self.verdict_var)

            # 检测参数
            cfgbox = ttk.LabelFrame(panel, text=' 检测参数 ', padding=10)
            cfgbox.pack(fill='x', pady=(0, 10))
            self._add_cfg_row(cfgbox, 0, '摄像头编号', self.cam_var)
            self._add_cfg_row(cfgbox, 1, '清晰度阈值', self.sharp_thr_var)
            self._add_cfg_row(cfgbox, 2, '瑕疵数量阈值', self.defect_thr_var)
            self._add_cfg_row(cfgbox, 3, '黑点灰度阈值', self.dark_thr_var)
            self._add_cfg_row(cfgbox, 4, 'Tesseract路径', self.tess_var)
            ttk.Label(cfgbox, text='Tesseract路径留空则自动查找', foreground='#888',
                      font=('Microsoft YaHei UI', 8)).grid(row=5, column=1, sticky='w', padx=(8, 0))
            self.ocr_status_var = tk.StringVar(value='就绪' if self.ocr_ready else '未找到(可手动填路径)')
            ttk.Label(cfgbox, text='OCR引擎:').grid(row=6, column=0, sticky='w', pady=3)
            ttk.Label(cfgbox, textvariable=self.ocr_status_var, foreground='#555').grid(
                row=6, column=1, sticky='w', padx=(8, 0))

            # 报告信息
            rep = ttk.LabelFrame(panel, text=' 报告 ', padding=10)
            rep.pack(fill='x')
            ttk.Label(rep, text='CSV报告:').grid(row=0, column=0, sticky='nw')
            ttk.Label(rep, text=str(REPORT_CSV), wraplength=220, foreground='#555',
                      justify='left').grid(row=0, column=1, sticky='w', padx=(8, 0))
            self.count_var = tk.StringVar(value='')
            ttk.Label(rep, textvariable=self.count_var).grid(row=1, column=1, sticky='w',
                                                             padx=(8, 0), pady=(4, 0))
            self._update_count()

        @staticmethod
        def _add_result_row(parent, row, name, var):
            ttk.Label(parent, text=name + ':').grid(row=row, column=0, sticky='w', pady=3)
            lbl = tk.Label(parent, textvariable=var, font=('Microsoft YaHei UI', 11, 'bold'),
                           anchor='w', fg='#333333')
            lbl.grid(row=row, column=1, sticky='we', padx=(8, 0), pady=3)
            parent.columnconfigure(1, weight=1)
            return lbl

        @staticmethod
        def _add_cfg_row(parent, row, name, var):
            ttk.Label(parent, text=name + ':').grid(row=row, column=0, sticky='w', pady=3)
            ttk.Entry(parent, textvariable=var, width=18).grid(
                row=row, column=1, sticky='we', padx=(8, 0), pady=3)
            parent.columnconfigure(1, weight=1)

        # ---------- 采集 ----------
        def start_capture(self):
            self.stop_capture()
            try:
                idx = int(str(self.cam_var.get()).strip())
            except ValueError:
                idx = 0
            cap = None
            for api in (cv2.CAP_DSHOW, cv2.CAP_ANY):
                c = cv2.VideoCapture(idx, api)
                if c.isOpened():
                    cap = c
                    break
                c.release()
            if cap is None:
                self._set_status(f'摄像头 {idx} 打开失败')
                messagebox.showerror('错误', f'无法打开摄像头 {idx}\n请检查设备连接、编号或是否被其他程序占用')
                return
            self.cap = cap
            self._set_status(f'摄像头 {idx} 采集中')
            logging.info('摄像头 %s 已打开', idx)

        def stop_capture(self):
            if self.cap is not None:
                self.cap.release()
                self.cap = None
                self._set_status('采集已停止')

        def _video_loop(self):
            if self.cap is not None and self.cap.isOpened():
                ok, frame = self.cap.read()
                if ok and frame is not None:
                    self.cur_frame = frame
                    if self.show_ann.get() and self.annotated_frame is not None:
                        self._refresh_preview(self.annotated_frame)
                    else:
                        self._refresh_preview(frame)
                    if not self.busy:
                        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                        score = ImageInspector.sharpness(gray)
                        self.score_var.set(f'{score:.1f}')
                        self._set_focus(score, self._read_cfg().sharpness_threshold)
                else:
                    self._set_status('读取摄像头画面失败')
            self.after(33, self._video_loop)

        def _refresh_preview(self, frame):
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil = Image.fromarray(rgb)
            h, w = rgb.shape[:2]
            box_w = max(self.video_box.winfo_width(), 100)
            box_h = max(self.video_box.winfo_height(), 100)
            scale = min(box_w / w, box_h / h, 1.0)
            if scale < 1.0:
                pil = pil.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
            self._tk_img = ImageTk.PhotoImage(pil)
            self.video_lbl.configure(image=self._tk_img, text='')

        def save_screenshot(self):
            if self.cur_frame is None:
                messagebox.showwarning('提示', '当前没有画面, 请先开始采集')
                return
            SHOT_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            path = SHOT_DIR / f'screenshot_{stamp}.jpg'
            imwrite_unicode(path, self.cur_frame)
            self._set_status(f'截图已保存: {path}')
            logging.info('截图已保存: %s', path)

        # ---------- 检测 ----------
        def run_detection(self):
            if self.busy:
                return
            if self.cur_frame is None:
                messagebox.showwarning('提示', '当前没有画面, 请先开始采集')
                return
            self.ocr_ready = configure_tesseract(str(self.tess_var.get()).strip())
            self.ocr_status_var.set('就绪' if self.ocr_ready else '未找到(可手动填路径)')
            if not self.ocr_ready:
                self._set_status('警告: 未找到 Tesseract, OCR 跳过, 其余检测继续')
            self.busy = True
            self._set_status('正在执行检测...')
            threading.Thread(target=self._detect_worker,
                             args=(self.cur_frame.copy(), self._read_cfg()), daemon=True).start()

        def _detect_worker(self, frame, cfg):
            result = {}
            try:
                result = inspect_frame(frame, cfg, save_dir=SHOT_DIR)
                record_to_csv(result, REPORT_CSV)
            except Exception as e:
                logging.exception('检测失败')
                result = {'error': str(e)}
            try:
                self.after(0, self._on_detect_done, result)
            except Exception:
                pass

        def _on_detect_done(self, result):
            self.busy = False
            if 'error' in result:
                self._set_status('检测失败: ' + result['error'])
                messagebox.showerror('错误', '检测失败: ' + result['error'])
                return
            self.annotated_frame = result['annotated']
            if self.show_ann.get():
                self._refresh_preview(self.annotated_frame)
            self.score_var.set(f"{result['score']:.1f}")
            self.focus_var.set(result['focus_label'])
            ok = result['focus_label'] == '对焦正常'
            self._colorize(self.score_lbl, ok)
            self._colorize(self.focus_lbl, ok)
            self.ocr_text_var.set(result['ocr_text'] or '(空)')
            self.defect_res_var.set(str(result['defects']))
            self.verdict_var.set(result['verdict'])
            self._colorize(self.verdict_lbl, result['verdict'] == '合格')
            self._update_count()
            self._set_status('检测完成: %s | 分数 %.1f | 瑕疵 %d' %
                             (result['verdict'], result['score'], result['defects']))
            logging.info('检测完成: %s', {k: v for k, v in result.items() if k != 'annotated'})

        def _set_focus(self, score, thr):
            ok = score >= thr
            self.focus_var.set('对焦正常' if ok else '虚焦模糊')
            self._colorize(self.score_lbl, ok)
            self._colorize(self.focus_lbl, ok)

        @staticmethod
        def _colorize(lbl, ok):
            lbl.configure(foreground='#1a7f37' if ok else '#c62828')

        def _read_cfg(self):
            def _parse(var, cast, default):
                try:
                    return cast(str(var.get()).strip())
                except Exception:
                    return default
            return InspectConfig(
                sharpness_threshold=_parse(self.sharp_thr_var, float, 60.0),
                defect_count_threshold=_parse(self.defect_thr_var, int, 5),
                dark_gray_threshold=_parse(self.dark_thr_var, int, 60),
            )

        def _update_count(self):
            try:
                if REPORT_CSV.is_file():
                    n = len(pd.read_csv(REPORT_CSV, encoding='utf-8-sig'))
                    self.count_var.set(f'检测记录: {n} 条')
                else:
                    self.count_var.set('检测记录: 0 条')
            except Exception:
                self.count_var.set('')

        def _set_status(self, text):
            self.status_var.set(text)

        def _on_close(self):
            self.stop_capture()
            self.destroy()

    setup_logging()
    logging.info('GUI 启动')
    app = QCApp()
    app.mainloop()


# ============================== CLI ==============================

def build_parser():
    p = argparse.ArgumentParser(
        prog='camera_qc_tool',
        description='摄像头智能聚焦识别质检工具(CLI): 对图片执行清晰度/OCR/瑕疵检测, 输出JSON与CSV')
    p.add_argument('images', nargs='+', help='待检测图片路径, 支持中文路径与多张')
    p.add_argument('--csv', default=str(REPORT_CSV), help=f'CSV报告路径 (默认: {REPORT_CSV})')
    p.add_argument('--save-dir', default=str(SHOT_DIR), help=f'标注截图保存目录 (默认: {SHOT_DIR})')
    p.add_argument('--sharpness-threshold', type=float, default=60.0, help='清晰度阈值, 低于判虚焦 (默认60)')
    p.add_argument('--defect-threshold', type=int, default=5, help='瑕疵数量阈值, 超过判不良 (默认5)')
    p.add_argument('--dark-threshold', type=int, default=60, help='黑点灰度阈值0-255 (默认60)')
    p.add_argument('--lang', default='eng', help='OCR语言 (默认eng, 可chi_sim+eng)')
    p.add_argument('--tesseract', default='', help='tesseract.exe完整路径 (默认自动查找)')
    p.add_argument('--no-shot', action='store_true', help='不保存标注截图')
    return p


def run_cli(argv=None):
    args = build_parser().parse_args(argv)
    setup_logging()
    ocr_ready = configure_tesseract(args.tesseract)
    if not ocr_ready:
        logging.warning('未找到 Tesseract OCR, OCR 跳过')

    cfg = InspectConfig(sharpness_threshold=args.sharpness_threshold,
                        defect_count_threshold=args.defect_threshold,
                        dark_gray_threshold=args.dark_threshold,
                        ocr_lang=args.lang)
    save_dir = None if args.no_shot else Path(args.save_dir)
    results, code = [], 0
    for img_path in args.images:
        p = Path(img_path)
        if not p.is_file():
            print(f'[error] 文件不存在: {p}', file=sys.stderr)
            code = max(code, 2)
            continue
        frame = cv2.imdecode(np.fromfile(str(p), dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            print(f'[error] 图像读取失败: {p}', file=sys.stderr)
            code = max(code, 2)
            continue
        try:
            result = inspect_frame(frame, cfg, save_dir=save_dir)
            record_to_csv(result, Path(args.csv))
            result.pop('annotated', None)
            result['image'] = str(p.resolve())
            results.append(result)
            logging.info('%s -> %s (分数%.1f 瑕疵%d)', p.name, result['verdict'],
                         result['score'], result['defects'])
        except Exception as e:
            logging.exception('检测失败: %s', p)
            print(f'[error] 检测失败: {p}: {e}', file=sys.stderr)
            code = max(code, 1)

    payload = {'csv': str(Path(args.csv).resolve()),
               'ocr_available': ocr_ready,
               'total': len(results),
               'results': results}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


def main():
    setup_logging()
    if len(sys.argv) > 1:  # 带参数 => CLI 模式
        sys.exit(run_cli(sys.argv[1:]))
    run_gui()  # 无参数 => GUI 模式


if __name__ == '__main__':
    main()
