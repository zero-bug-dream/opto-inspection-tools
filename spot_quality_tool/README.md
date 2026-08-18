# 光斑图像质量分析工具

> 📦 属于 [opto-inspection-tools](../) 光电视觉质检工具集

面向光电器件装配质检场景：激光/准直光源装配完成后，用手机手电筒拍摄光斑照片，
软件分析光斑的 **中心位置、等效直径、圆度、相对画面中心的偏心偏移**，自动给出
【合格 / 偏心超差 / 圆度不良】判定，并生成标注图与 CSV 检测报告。

- 仅读取本地图片，**不调用摄像头**，无硬件兼容问题
- 双入口：tkinter 桌面 GUI + CLI 命令行（供 subprocess 调用）
- 兼容 Windows 中文路径、GBK/UTF-8 编码，CSV 用 UTF-8-SIG 保存（Excel 直接打开不乱码）

## 目录结构

```
spot_quality_tool/
├── spot_analyzer.py      # 主程序（GUI + CLI 一体）
├── self_test.py          # 自测脚本（生成标准测试样例并校验精度）
├── requirements.txt      # 依赖清单
├── build_exe.bat         # PyInstaller 一键打包脚本
├── test_samples/         # 自测生成的 4 张标准测试图
├── outputs/              # 标注结果图输出目录（自动创建）
└── detection_report.csv  # 检测报告（自动创建/追加）
```

## 环境安装

```bat
cd spot_quality_tool
pip install -r requirements.txt
```

依赖：opencv-python、pandas；tkinter 为 Python 自带库（Windows 官方安装包已内置）。

## GUI 使用

```bat
python spot_analyzer.py
```

1. 【打开图片】选择光斑照片（png/jpg/bmp/tif，支持中文路径）
2. 输入判定阈值：圆度下限（默认 0.85）、偏心偏移上限像素值（默认 50 px）
3. 【执行光斑分析】：窗口显示标注图（绿=光斑轮廓，红=拟合椭圆与画面中心十字，
   蓝=中心偏移连线），下方输出全部指标与判定结果；标注图自动存入 `outputs/`，
   记录自动追加到 `detection_report.csv`
4. 【保存结果】：把当前标注图另存到指定位置

## CLI 使用（供 subprocess 调用）

```bat
python spot_analyzer.py --cli 图片路径 [选项]
:: 或直接: python spot_analyzer.py 图片路径 [选项]

选项:
  --csv 路径             CSV报告路径（默认: 程序目录/detection_report.csv）
  --out-dir 目录         标注图输出目录（默认: 程序目录/outputs）
  --min-roundness 0.85   圆度下限 0~1
  --max-offset 50        偏心偏移最大允许值（像素）
  --no-save-img          不保存标注图
  --fail-on-ng           判定不合格时退出码返回 1
```

退出码约定：`0` 完成分析且合格（或未加 --fail-on-ng 时完成分析）、`1` 判定不合格、
`2` 分析出错（文件不存在/未检测到光斑等）。stdout 输出 `VERDICT: / CENTER: /
DIAMETER: / ROUNDNESS: / OFFSET: / OUT_IMAGE: / CSV:` 行，便于程序解析。

### Python subprocess 调用示例

```python
import subprocess

r = subprocess.run(
    ['python', 'spot_analyzer.py', '--cli',
     r'测试图片.jpg', '--min-roundness', '0.9', '--max-offset', '30',
     '--csv', r'.\report.csv', '--fail-on-ng'],
    capture_output=True, text=True, encoding='utf-8')
print('退出码:', r.returncode)   # 0=合格 1=不合格 2=出错
print(r.stdout)                   # VERDICT: 合格 ...
```

## 测试样例说明

运行 `python self_test.py` 会在 `test_samples/` 下生成 4 张 800×600 标准测试图：

| 样例 | 内容 | 期望结果 |
|---|---|---|
| 01_圆斑_合格.png | 黑底白色正圆，直径160px，圆心(400,300)=画面中心 | 合格；圆度≥0.97 |
| 02_圆斑_偏心超差.png | 直径200px，圆心(520,300)，偏离画面中心120px | 偏心超差；偏移≈120px |
| 03_椭圆_圆度不良.png | 2:1 椭圆(400×200)，圆心在画面中心 | 圆度不良；圆度≈0.5 |
| 04_暗斑_白底.png | 白底黑色圆斑 | 合格（验证暗斑自适应） |

也可用系统画图(mspaint)自制：新建 800×600 画布，黑色填充，白色实心椭圆工具绘制，
保存 PNG 后直接打开分析。

## EXE 打包（PyInstaller）

```bat
pip install pyinstaller

:: GUI 版（无控制台窗口，双击运行）
pyinstaller -F -w -n SpotQualityGUI --distpath dist_gui spot_analyzer.py

:: CLI 版（带控制台，供 subprocess 调用；若无需跨进程调用可只打 GUI 版）
pyinstaller -F -c -n SpotQualityCLI --distpath dist_cli spot_analyzer.py
```

或直接双击运行 `build_exe.bat`。EXE 生成于 `dist_gui\`、`dist_cli\`，
**CSV 报告与 outputs 目录自动生成在 EXE 同级目录**。
CLI 版调用示例：`SpotQualityCLI.exe --cli 光斑1.jpg --fail-on-ng`。

## 自测验证步骤（无专业仪器）

### A. 画图软件精确验证（推荐先做，全部可量化）

1. 画布 800×600 黑色填充 → 白色实心圆（Shift 约束正圆）。画图状态栏实时显示椭圆的
   **位置(左上角x,y)与尺寸(宽×高)**，据此计算圆心 = 左上角 + 尺寸/2，这就是真值。
2. 软件分析后核对：
   - 光斑中心 vs 手工计算的圆心：误差 ≤ 2 px；
   - 等效直径 vs 绘制直径：误差 ≤ 2%；
   - 正圆圆度 ≥ 0.97。
3. 画 2:1 椭圆（如 200×100）再测：圆度应 ≈ 0.5，验证圆度指标线性正确。
4. 偏心验证：把圆心画在偏离画面中心已知像素的位置（800×600 画面中心为 (400,300)，
   画到 (520,300) 预期偏移 120 px），软件输出与预期误差 ≤ 2 px。
5. 暗斑验证：白底画黑圆，结果应与黑底白圆一致（验证亮/暗自适应）。
6. 判定验证：把偏心上限调小到 10 → 圆心(520,300)的图应输出【偏心超差】；
   把圆度下限调到 0.999 → 椭圆图应输出【圆度不良】；恢复默认 → 【合格】。

### B. 手机手电筒真实光斑验证

1. 暗室中手机手电筒垂直照射白墙，另一手机固定机位拍摄。
2. 重复性：同一位置连拍 3 张，中心坐标波动 ≤ 3 px、圆度波动 ≤ 0.01。
3. 直径折算：卷尺量墙面光斑直径 d(cm) 与画面覆盖的墙面宽度 D(cm)，
   则 软件等效直径px / 图片宽度px ≈ d / D，误差 ≤ 5%。
4. 偏心验证：手电筒横向平移 10cm 再拍，两图光斑中心像素差 / 图片宽度px × D(cm) ≈ 10cm。
5. CSV 核对：Excel 打开 detection_report.csv，中文不乱码，字段与软件界面一致。

## 常见问题

- **提示"未检测到光斑轮廓"**：光斑与背景对比度不足、画面全黑/全白或光斑充满画面。
  保证暗环境拍摄、光斑不要顶到画面边缘。
- **中文路径打不开**：程序内部已用 imdecode 方式绕过 cv2.imread 的编码限制，正常支持。
- **Excel 打开 CSV 乱码**：报告以 UTF-8-SIG 保存；若被旧软件另存为 GBK，程序读取时
  也会自动兼容（utf-8-sig → gbk 回退）。
