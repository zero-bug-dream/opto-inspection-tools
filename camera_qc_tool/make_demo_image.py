# -*- coding: utf-8 -*-
"""生成演示测试图片, 用于无摄像头环境下验证检测流程:
python make_demo_image.py [--out demo_images]
生成: demo_ok / demo_defect(黑点超限) / demo_blur(虚焦) / demo_both
"""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

# 控制台 UTF-8 输出, 避免 GBK 控制台中文乱码
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


def make_image(w=1280, h=720, serial='SN-20250318-0042', dots=0, blur=0.0, seed=7):
    rng = np.random.default_rng(seed)
    grad = np.tile(np.linspace(226, 240, w, dtype=np.uint8), (h, 1))
    img = np.stack([grad, grad, grad], axis=-1)

    # 产品结构线与序列号 (灰度>90, 不会被黑点阈值误检)
    cv2.rectangle(img, (40, 40), (w - 40, h - 40), (110, 110, 110), 3)
    cv2.line(img, (70, 200), (w - 70, 200), (110, 110, 110), 2)
    cv2.putText(img, serial, (70, 130), cv2.FONT_HERSHEY_SIMPLEX, 2.2,
                (90, 90, 90), 4, cv2.LINE_AA)

    # 黑点脏污 (深色核心 + 浅色晕染, 模拟灰尘/脏点)
    for _ in range(dots):
        x, y = int(rng.integers(120, w - 120)), int(rng.integers(220, h - 40))
        r = int(rng.integers(3, 11))
        cv2.circle(img, (x, y), r + 3, (100, 100, 100), 2, cv2.LINE_AA)
        cv2.circle(img, (x, y), r, (20, 20, 20), -1, cv2.LINE_AA)

    if blur > 0:  # 高斯模糊模拟镜头虚焦
        img = cv2.GaussianBlur(img, (0, 0), blur)
    return img


def main():
    ap = argparse.ArgumentParser(description='生成演示检测图片')
    ap.add_argument('--out', default='demo_images', help='输出目录 (默认 demo_images)')
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    cases = {
        'demo_ok.jpg': dict(dots=0, blur=0),
        'demo_defect.jpg': dict(dots=16, blur=0),
        'demo_blur.jpg': dict(dots=0, blur=10),
        'demo_both.jpg': dict(dots=16, blur=5),
    }
    for name, kw in cases.items():
        path = out / name
        cv2.imwrite(str(path), make_image(**kw))
        print(f'已生成: {path}')


if __name__ == '__main__':
    main()
