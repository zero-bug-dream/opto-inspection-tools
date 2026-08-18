# -*- coding: utf-8 -*-
"""自测脚本：验证算法精度、中文路径、CSV追加、CLI子进程调用、GUI冒烟。
用法: python self_test.py
生成的标准测试样例会输出到 test_samples/ 目录，可直接用GUI打开核对。
"""
import os
import subprocess
import sys

import cv2
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spot_analyzer as sa

SAMPLES = os.path.join(HERE, 'test_samples')
passed, failed = [], []


def check(name, cond, detail=''):
    (passed if cond else failed).append(name)
    print('[%s] %s %s' % ('PASS' if cond else 'FAIL', name, detail))


# ---------- 1. 生成标准测试样例 ----------
os.makedirs(SAMPLES, exist_ok=True)
img_ok = np.zeros((600, 800, 3), np.uint8)
cv2.circle(img_ok, (400, 300), 80, (255, 255, 255), -1)          # 圆心=画面中心, 直径160
img_off = np.zeros((600, 800, 3), np.uint8)
cv2.circle(img_off, (520, 300), 100, (255, 255, 255), -1)        # 偏右120px, 直径200
img_ell = np.zeros((600, 800, 3), np.uint8)
cv2.ellipse(img_ell, (400, 300), (200, 100), 0, 0, 360, (255, 255, 255), -1)  # 2:1椭圆
img_dark = np.full((600, 800, 3), 255, np.uint8)
cv2.circle(img_dark, (400, 300), 80, (0, 0, 0), -1)              # 白底暗斑
samples = [('01_圆斑_合格.png', img_ok), ('02_圆斑_偏心超差.png', img_off),
           ('03_椭圆_圆度不良.png', img_ell), ('04_暗斑_白底.png', img_dark)]
for name, img in samples:
    sa.imwrite_cn(os.path.join(SAMPLES, name), img)  # 中文名用 imwrite_cn，cv2.imwrite 会乱码

# ---------- 2. 算法精度验证 ----------
r, _ = sa.analyze_spot(img_ok, 0.85, 50)
check('合格圆斑-中心', abs(r['cx'] - 400) <= 2 and abs(r['cy'] - 300) <= 2,
      'cx=%.1f cy=%.1f' % (r['cx'], r['cy']))
check('合格圆斑-直径', abs(r['diam'] - 160) / 160 < 0.02, 'diam=%.1f' % r['diam'])
check('合格圆斑-圆度', r['roundness'] > 0.97, 'roundness=%.4f' % r['roundness'])
check('合格圆斑-判定', r['verdict'] == '合格', r['verdict'])

r, _ = sa.analyze_spot(img_off, 0.85, 50)
check('偏心圆斑-偏移量', abs(r['offset'] - 120) <= 2, 'offset=%.1f' % r['offset'])
check('偏心圆斑-判定', r['verdict'] == '偏心超差', r['verdict'])

r, _ = sa.analyze_spot(img_ell, 0.85, 50)
check('椭圆-圆度≈0.5', 0.45 <= r['roundness'] <= 0.55, 'roundness=%.4f' % r['roundness'])
check('椭圆-判定', r['verdict'] == '圆度不良', r['verdict'])

r, _ = sa.analyze_spot(img_dark, 0.85, 50)
check('暗斑-自适应识别', r['verdict'] == '合格' and abs(r['cx'] - 400) <= 2,
      'verdict=%s cx=%.1f' % (r['verdict'], r['cx']))

# ---------- 3. 中文路径读写 + CSV 追加（utf-8-sig） ----------
csv_t = os.path.join(HERE, '测试报告.csv')
out_dir_t = os.path.join(HERE, '输出 目录')
if os.path.exists(csv_t):
    os.remove(csv_t)
img_cn = os.path.join(SAMPLES, '01_圆斑_合格.png')
res1 = sa.run_analysis(img_cn, 0.85, 50, csv_path=csv_t, out_dir=out_dir_t)
res2 = sa.run_analysis(img_cn, 0.85, 50, csv_path=csv_t, out_dir=out_dir_t)
df = pd.read_csv(csv_t, encoding='utf-8-sig')
check('CSV-字段完整', list(df.columns) == sa.CSV_COLUMNS, ','.join(df.columns))
check('CSV-追加两行', len(df) == 2, 'rows=%d' % len(df))
check('CSV-内容正确', df.iloc[0]['判定结果'] == '合格' and abs(df.iloc[0]['等效直径'] - 160) < 3)
check('中文路径标注图', os.path.isfile(res1['out_img']), res1['out_img'])

# ---------- 4. CLI 子进程调用（模拟外部程序 subprocess） ----------
def run_cli(*args):
    return subprocess.run([sys.executable, os.path.join(HERE, 'spot_analyzer.py'), '--cli'] + list(args),
                          capture_output=True, text=True, encoding='utf-8')

p = run_cli(img_cn, '--csv', csv_t, '--out-dir', out_dir_t, '--fail-on-ng')
check('CLI-合格退出码0', p.returncode == 0, 'rc=%d' % p.returncode)
check('CLI-输出VERDICT', 'VERDICT: 合格' in p.stdout, p.stdout.strip().splitlines()[-1])

p = run_cli(os.path.join(SAMPLES, '02_圆斑_偏心超差.png'), '--csv', csv_t, '--out-dir', out_dir_t, '--fail-on-ng')
check('CLI-NG退出码1', p.returncode == 1, 'rc=%d' % p.returncode)
check('CLI-输出偏心超差', 'VERDICT: 偏心超差' in p.stdout, p.stdout.strip().splitlines()[-1])

p = run_cli(os.path.join(HERE, '不存在.png'), '--csv', csv_t)
check('CLI-坏文件退出码2', p.returncode == 2, 'rc=%d' % p.returncode)

# ---------- 5. GUI 冒烟测试（无显示环境自动跳过） ----------
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    gui = sa.SpotGUI(root)
    gui.image_path = img_cn
    gui.orig_bgr = sa.imread_cn(img_cn)
    gui.var_min_r.set('0.85')
    gui.var_max_off.set('50')
    gui.analyze()
    ok_gui = gui.last_result is not None and gui.last_result['verdict'] == '合格'
    check('GUI-分析流程', ok_gui, str(gui.last_result and gui.last_result['verdict']))
    root.destroy()
except tk.TclError as e:
    print('[SKIP] GUI冒烟（当前会话无桌面显示: %s）' % e)
except ImportError:
    print('[SKIP] GUI冒烟（tkinter不可用）')

# ---------- 汇总 ----------
print('\n==== 自测结果: %d 通过 / %d 失败 ====' % (len(passed), len(failed)))
if failed:
    print('失败项: %s' % ', '.join(failed))
sys.exit(1 if failed else 0)
