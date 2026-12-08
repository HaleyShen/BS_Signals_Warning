# -*- coding: utf-8 -*-
"""
从截图中提取红色"卖"、绿色"买"信号字符的模板(一次性工具)。

原理:信号字符是纯色(红/绿),先严格阈值找到贯穿全图的信号竖线,
再用宽松阈值(容忍抗锯齿边缘)在线旁窗口内取字符色块,保存为模板。

用法: python make_templates.py [截图文件]   (默认 candidate.png)
生成: tpl_sell.png (红"卖"), tpl_buy.png (绿"买")
如果行情软件换了字体/字号/配色,重新运行本脚本即可。
"""
import sys
import cv2
import numpy as np

SRC = sys.argv[1] if len(sys.argv) > 1 else "candidate.png"

img = cv2.imread(SRC)
if img is None:
    raise SystemExit(f"读不到截图: {SRC}")
h, w = img.shape[:2]
b, g, r = img[:, :, 0].astype(int), img[:, :, 1].astype(int), img[:, :, 2].astype(int)

# 严格阈值: 用于找贯穿全图的竖线(只要线芯,避免杂色干扰)
STRICT = {"sell": (r > 180) & (g < 90) & (b < 90),
          "buy":  (g > 180) & (r < 90) & (b < 90)}
# 宽松阈值: 用于取字符(包含抗锯齿边缘,笔画更完整)
LOOSE = {"sell": (r > 120) & (r - g > 50) & (r - b > 50),
         "buy":  (g > 120) & (g - r > 50) & (g - b > 50)}


def find_lines(mask):
    """贯穿图表高度 30% 以上的纯色竖线,返回中心 x 列表。"""
    cols = np.where(mask.sum(axis=0) > h * 0.3)[0]
    groups = []
    if len(cols):
        s = p = cols[0]
        for c in cols[1:]:
            if c - p > 5:
                groups.append((s + p) // 2)
                s = c
            p = c
        groups.append((s + p) // 2)
    return groups


def extract_char(loose, lx):
    """在竖线旁 ±80px 窗口内找字符色块,返回模板(0/255)及其左上角坐标。"""
    x0, x1 = max(0, lx - 80), min(w, lx + 80)
    strip = loose[:, x0:x1].copy()
    # 去掉竖线:贯穿高度的列(含抗锯齿光晕)整列置空,再向外各扩 1 列
    line_cols = np.where(strip.sum(axis=0) > h * 0.3)[0]
    for c in line_cols:
        strip[:, max(0, c - 1):c + 2] = False
    # 膨胀把抗锯齿断裂的笔画连成一块,只为拿外接框
    dil = cv2.dilate(strip.astype(np.uint8), np.ones((5, 5), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(dil, 8)
    best = None
    for i in range(1, n):
        x, y, cw, ch, area = stats[i]
        if 15 <= cw <= 60 and 15 <= ch <= 60 and area >= 150:
            if best is None or area > best[4]:
                best = (x, y, cw, ch, area)
    if best is None:
        return None, None
    x, y, cw, ch, _ = best
    tpl = strip[y:y + ch, x:x + cw].astype(np.uint8) * 255
    return tpl, (x0 + x, y)


for name in ("sell", "buy"):
    for lx in find_lines(STRICT[name]):
        tpl, pos = extract_char(LOOSE[name], lx)
        if tpl is not None:
            fn = f"tpl_{name}.png"
            cv2.imwrite(fn, tpl)
            print(f"{name}: 竖线 x={lx} 字符左上角={pos} 尺寸={tpl.shape[1]}x{tpl.shape[0]} -> {fn}")
            break
    else:
        print(f"{name}: 未找到可用字符,请检查截图")
