# 镜头景深与视场计算器(dof_calculator)

> 📦 属于 [opto-inspection-tools](../) 光电视觉质检工具集

光学成像参数计算工具:**景深(近/远/总)、超焦距、物方视场宽高**。
GUI + CLI 一体,仅用 Python 内置库(tkinter/csv/math),无需任何第三方依赖,
可打包为单文件 EXE 分发。

## 功能

- 标准景深几何光学公式:近景深 `Dn = s·f²/(f² + N·c·(s−f))`,
  远景深 `Df = s·f²/(f² − N·c·(s−f))`,分母 ≤ 0 时远景深为无穷;
- 弥散圆默认取传感器对角线/1500(可手动指定 µm);
- 物方视场 = 传感器尺寸 × 工作距离 / 焦距;
- 每次计算自动追加 `dof_records.csv`(UTF-8-SIG,Excel 直接打开不乱码),
  GUI 内置历史记录列表,可一键清空。

## 使用

### GUI 模式(无参数)

```bat
python dof_calculator.py
```

### CLI 模式(供 subprocess 调用)

```bat
python dof_calculator.py --focal 25 --fnumber 2.8 --sw 8.8 --sh 6.6 --wd 500
```

参数:`--focal` 焦距(mm)、`--fnumber` F 数、`--sw/--sh` 传感器宽高(mm)、
`--wd` 工作距离(mm)、`--coc` 弥散圆直径(µm,可选)。

stdout 输出各项结果(UTF-8),并追加 CSV 记录。

## 自检

```bat
python test_selfcheck.py
```

算例:f=25mm、F=2.8、2/3" 传感器 8.8×6.6mm、工作距离 500mm
→ 近景深≈492.32mm、远景深≈507.93mm、总景深≈15.61mm、视场 176×132mm。

## 打包 EXE

```bat
build.bat
```

产出 `dist\DOFCalc.exe`(GUI,无控制台)与 `dist\DOFCalcCLI.exe`(CLI,带控制台)。
CSV 记录自动生成在 EXE 同级目录。
