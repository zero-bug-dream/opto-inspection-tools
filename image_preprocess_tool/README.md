# 图片批量预处理工具(image_preprocess_tool)

> 📦 属于 [opto-inspection-tools](../) 光电视觉质检工具集

批量图片**缩放 / 裁剪**桌面工具:直接运行启动 tkinter GUI,
带参数运行进入 CLI 模式(可供 subprocess 调用)。
仅处理 jpg/jpeg/png,不修改原图,结果写入输出文件夹并生成 CSV 日志。

## 功能

- 等比例缩放(保持宽高比,默认)
- 强制拉伸缩放
- 批量裁剪
- EXIF 方向自动修正(PIL exif_transpose)
- RGBA 透明通道合成到白底
- 兼容中文路径(imdecode+fromfile / imencode+tofile)

## 安装

```bat
pip install -r requirements.txt
```

依赖:opencv-python、pillow。

## 使用

### GUI 模式(无参数启动)

```bat
python image_preprocess.py
```

### CLI 模式

```bat
python image_preprocess.py --input test_in --output out --width 800 --height 600 --mode ratio
```

参数说明:

| 参数 | 说明 |
| --- | --- |
| `--input` | 输入图片目录 |
| `--output` | 输出目录 |
| `--width / --height` | 目标尺寸(像素) |
| `--mode` | `ratio`(等比例)或 `stretch`(强制拉伸) |
| `--crop` | 是否裁剪 |

## 自测

```bat
python make_test_images.py   # 生成测试图(含中文文件名与不同格式)
```

`test_in/` 目录含各格式测试图(含中文名文件),`notes.txt` 为非图片文件,
用于验证"非图片自动跳过"逻辑。
