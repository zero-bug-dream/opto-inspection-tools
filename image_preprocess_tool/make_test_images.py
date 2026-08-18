# -*- coding: utf-8 -*-
"""自测辅助: 生成测试图片到 ./test_in(含中文名、需跳过的非图片文件), 可重复运行。"""
from pathlib import Path

from PIL import Image

OUT = Path(__file__).parent / "test_in"
OUT.mkdir(exist_ok=True)


def make(name, size, color, mode="RGB"):
    Image.new(mode, size, color).save(OUT / name)
    print(f"生成 {name} {size}")


make("a_800x600.jpg", (800, 600), (200, 60, 60))
make("b_600x800.png", (600, 800), (60, 160, 60), mode="RGBA")
make("c_400x400.jpeg", (400, 400), (60, 60, 200))
make("中文名_1000x500.jpg", (1000, 500), (200, 180, 60))
make("d_320x240.bmp", (320, 240), (120, 120, 120))  # 不支持的格式 -> 应被跳过
(OUT / "notes.txt").write_text("非图片文件, 应被跳过", encoding="utf-8")
print("完成, 测试图片位于:", OUT)
