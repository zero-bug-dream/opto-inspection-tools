# 摄像头智能聚焦识别质检软件

> 📦 属于 [opto-inspection-tools](../) 光电视觉质检工具集

tkinter 桌面工具 + CLI 双模式：摄像头实时预览、拉普拉斯清晰度评分（对焦正常/虚焦模糊）、
Tesseract OCR 序列号识别、黑点脏污瑕疵统计、CSV 检测报告自动记录。

## 环境要求

- Windows 10/11
- Python 3.9 - 3.12（推荐 3.11）
- Tesseract OCR 5.x：下载 [UB-Mannheim 安装包](https://github.com/UB-Mannheim/tesseract/wiki)，
  默认安装到 `C:\Program Files\Tesseract-OCR`（程序会自动查找；也可在 GUI 里手动填路径，
  或设置环境变量 `TESSERACT_CMD`）

## 安装

```bat
pip install -r requirements.txt
```

## 使用

### GUI 模式（不带参数启动）

```bat
python camera_qc_tool.py
```

1. 摄像头编号填 `0`（默认），点「开始采集」，实时预览 + 清晰度分数实时刷新；
2. 调整清晰度阈值 / 瑕疵数量阈值 / 黑点灰度阈值；
3. 点「执行检测」：OCR 识别编号、统计黑点、输出判定，勾选「叠加检测标注」查看红圈标记；
4. 「保存截图」手动存图；每次检测自动写 CSV 并保存标注截图。

### CLI 模式（带图片路径参数启动，供 subprocess 调用）

```bat
python camera_qc_tool.py demo_images\demo_defect.jpg
python camera_qc_tool.py demo_images\demo_ok.jpg demo_images\demo_blur.jpg --csv reports\detection_report.csv
python camera_qc_tool.py demo_images\demo_defect.jpg --sharpness-threshold 80 --defect-threshold 3 --no-shot
```

stdout 输出 JSON（utf-8），退出码：0 全部成功 / 1 部分检测失败 / 2 文件不存在或不可读。

### 生成演示图（无摄像头时测试）

```bat
python make_demo_image.py --out demo_images
```

## 输出目录

| 路径 | 内容 |
| --- | --- |
| `reports/detection_report.csv` | 检测报告（utf-8-sig，Excel 直接打开无乱码） |
| `screenshots/` | 标注截图 `detect_*.jpg` 与手动截图 `screenshot_*.jpg` |
| `logs/qc.log` | 运行日志 |

## CSV 字段

时间戳 / 清晰度分数 / 识别编号 / 瑕疵点数 / 判定结果 / 截图保存路径

## 打包 EXE

```bat
pip install pyinstaller
pyinstaller -F -w -n CameraQC_GUI --collect-all pytesseract camera_qc_tool.py
pyinstaller -F -c -n CameraQC_CLI --collect-all pytesseract camera_qc_tool.py
```

- 输出在 `dist\CameraQC_GUI.exe`（无控制台）与 `dist\CameraQC_CLI.exe`（带控制台，供 subprocess）；
- 目标机器仍需安装 Tesseract OCR（或把 tessdata 随包分发并设置 `TESSDATA_PREFIX`）；
- 若报 pandas hook 相关错误，追加 `--collect-all pandas`；启动慢可改用 `--onedir`。

## 常见问题

- 中文路径：读图用 `imdecode+fromfile`，写图用 `imencode+tofile`，全兼容；
- CSV 乱码：已用 `utf-8-sig` 编码；控制台中文：已重配 `utf-8`；
- Tesseract 找不到：GUI 参数区手动填 `tesseract.exe` 完整路径即可。
