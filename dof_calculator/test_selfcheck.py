# -*- coding: utf-8 -*-
"""自测脚本: 用已知算例校验 CLI 输出与 CSV 记录。
运行: python test_selfcheck.py
算例: f=25mm, F=2.8, 2/3" 传感器 8.8x6.6mm, 工作距离 500mm
期望: 近景深≈492.32mm, 远景深≈507.93mm, 总景深≈15.61mm, 视场 176x132mm
"""
import csv
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(HERE, "dof_calculator.py")
CSV = os.path.join(HERE, "dof_records.csv")

EXPECT = {
    "近景深(mm)": (492.32, 0.05),
    "远景深(mm)": (507.93, 0.05),
    "总景深(mm)": (15.61, 0.05),
    "物方视场宽度(mm)": (176.0, 0.1),
    "物方视场高度(mm)": (132.0, 0.1),
}


def main():
    cmd = [sys.executable, MAIN, "--focal", "25", "--fnumber", "2.8",
           "--sw", "8.8", "--sh", "6.6", "--wd", "500"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        print("FAIL: CLI 退出码", p.returncode, "| stderr:", p.stderr)
        return 1

    got = {}
    for line in p.stdout.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            try:
                got[k.strip()] = float(v.strip())
            except ValueError:
                pass

    ok = True
    for k, (exp, tol) in EXPECT.items():
        g = got.get(k)
        good = g is not None and abs(g - exp) <= tol
        print(("PASS" if good else "FAIL"), f"{k} => {g} (期望 {exp})")
        ok = ok and good

    # 校验 CSV 已追加且末行数值正确
    if os.path.exists(CSV):
        with open(CSV, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        data = [r for r in rows if r and r[0] != "时间戳"]
        if data:
            last = data[-1]
            near = float(last[7])
            good = abs(near - 492.32) <= 0.05
            print(("PASS" if good else "FAIL"),
                  f"CSV 末行近景深 => {near} (共 {len(data)} 条数据记录)")
            ok = ok and good
        else:
            print("FAIL: CSV 无数据记录")
            ok = False
    else:
        print("FAIL: CSV 未生成")
        ok = False

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
