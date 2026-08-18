# Opto-Inspection-Tools · 光电视觉质检与图像处理工具集

面向**光电器件装配与成像质检**场景的桌面工具合集：摄像头质检、光斑质量分析、
图片批量预处理、镜头景深计算。每个工具均为 **tkinter 图形界面 + CLI 命令行**双模式，
兼容 Windows 中文路径，CSV 报告使用 UTF-8-SIG 编码（Excel 直接打开不乱码），
可独立使用，也可通过 subprocess 集成到产线自动化流程。

| 工具 | 场景 | 一句话能力 |
| --- | --- | --- |
| [camera_qc_tool](./camera_qc_tool) | 摄像头质检 | 实时预览、清晰度评分、OCR 序列号、黑点脏污统计、CSV 报告 |
| [spot_quality_tool](./spot_quality_tool) | 光斑质检 | 光斑中心/直径/圆度/偏心分析，自动判定合格与超差 |
| [image_preprocess_tool](./image_preprocess_tool) | 图像预处理 | 批量缩放/裁剪，支持比例缩放、强制拉伸与 EXIF 方向修正 |
| [dof_calculator](./dof_calculator) | 光学计算 | 镜头景深/超焦距/物方视场计算，历史记录自动存档 |

## 工具特性

- **双模式入口**：无参数启动 GUI；带参数进入 CLI（stdout 输出结构化结果，退出码约定
  `0` 成功 / `1` 判定不合格 / `2` 出错），便于 subprocess 调用。
- **中文路径全兼容**：读图用 `imdecode+fromfile`、写图用 `imencode+tofile`，
  不依赖 cv2.imread 的编码限制。
- **报告即交付**：检测结果自动追加 CSV（UTF-8-SIG），标注图自动保存。
- **免专业仪器自测**：各工具内置演示图生成/自测脚本（如 `self_test.py`、
  `make_demo_image.py`、`make_test_images.py`），可量化验证精度。

## 快速开始

```bash
# 以 spot_quality_tool 为例（其余工具同理）
cd spot_quality_tool
pip install -r requirements.txt
python spot_analyzer.py                # GUI 模式
python spot_analyzer.py test_samples\01_圆斑_合格.png   # CLI 模式
```

## 环境要求

- Windows 10/11
- Python 3.9 - 3.12（推荐 3.11）
- 依赖：opencv-python、pandas、Pillow 等（见各子项目 requirements.txt）
- camera_qc_tool 的 OCR 功能需要 Tesseract OCR 5.x（[UB-Mannheim 安装包](https://github.com/UB-Mannheim/tesseract/wiki)）

## 打包 EXE

各工具均提供 PyInstaller 一键打包脚本或命令说明，可产出无控制台的 GUI 版
与带控制台的 CLI 版（供产线 subprocess 调用）。

## 许可

[MIT License](./LICENSE) · 欢迎 Star、Fork、提 Issue 或 PR。
