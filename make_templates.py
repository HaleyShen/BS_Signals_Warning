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
import socket

# 获取主机名
#Latitue 7320    DESKTOP-1MJOOUE
#Precision 7740  DESKTOP-LDQ260P
hostName = socket.gethostname()

is_primary_screen = False  # 设置为 True 表示使用主屏幕截图，False 表示使用副屏幕截图

if hostName == "DESKTOP-LDQ260P":
    if is_primary_screen:
        prefix = "precision_primary"
        image_name = f"{prefix}_candidate.png"
    else:
        prefix = "precision_secondary"
        image_name = f"{prefix}_candidate.png"
elif hostName == "DESKTOP-1MJOOUE":
    if is_primary_screen:
        prefix = "latitude_primary"
        image_name = f"{prefix}_candidate.png"
    else:
        prefix = "latitude_secondary"
        image_name = f"{prefix}_candidate.png"

SRC = sys.argv[1] if len(sys.argv) > 1 else image_name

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
    # 贯穿高度的列(含抗锯齿光晕)
    line_cols = np.where(strip.sum(axis=0) > h * 0.3)[0]
    # 竖线的纵向跨度;信号字符画在竖线旁,纵向必与竖线重叠,
    # 底部工具栏(如"增值"标签)等游离文字不重叠,据此排除
    if len(line_cols):
        # 竖线本身是一段连续色块。线列上会混入其他红色元素(顶部虚线、底部
        # 工具栏文字), 任取像素会把纵向跨度拉到全图, 使后面的重叠判别失效。
        # 改为: 多数线列同时为红的行, 取最长连续段作为线的真实跨度。
        rows = np.where(strip[:, line_cols].sum(axis=1) > len(line_cols) * 0.5)[0]
        y_lo = y_hi = s = p = rows[0]
        for c in rows[1:]:
            if c - p > 3:  # 允许 3px 以内的抗锯齿断裂
                if p - s > y_hi - y_lo:
                    y_lo, y_hi = s, p
                s = c
            p = c
        if p - s > y_hi - y_lo:
            y_lo, y_hi = s, p
    else:
        y_lo, y_hi = 0, h - 1
    # 去掉竖线:整列置空,再向外各扩 1 列
    for c in line_cols:
        strip[:, max(0, c - 1):c + 2] = False
    # 膨胀把抗锯齿断裂的笔画连成一块,只为拿外接框
    dil = cv2.dilate(strip.astype(np.uint8), np.ones((5, 5), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(dil, 8)
    cands = []
    for i in range(1, n):
        x, y, cw, ch, area = stats[i]
        if 15 <= cw <= 60 and 15 <= ch <= 60 and area >= 150:
            overlap = y <= y_hi + 40 and y + ch >= y_lo - 40
            if len(line_cols):
                l_left, l_right = line_cols.min(), line_cols.max()
                gap = max(x - l_right - 1, l_left - (x + cw) - 1, 0)
            else:
                gap = 0
            cands.append((overlap, gap, -area, x, y, cw, ch))
    if not cands:
        return None, None
    # 优先取与竖线纵向重叠的;再取紧贴竖线(间距最小)、面积最大者
    pool = [c for c in cands if c[0]] or cands
    _, _, neg_area, x, y, cw, ch = min(pool, key=lambda c: (c[1], c[2]))
    tpl = strip[y:y + ch, x:x + cw].astype(np.uint8) * 255
    return tpl, (x0 + x, y)


for name in ("sell", "buy"):
    for lx in find_lines(STRICT[name]):
        tpl, pos = extract_char(LOOSE[name], lx)
        if tpl is not None:
            fn = f"{prefix}_tpl_{name}.png"
            cv2.imwrite(fn, tpl)
            print(f"{name}: 竖线 x={lx} 字符左上角={pos} 尺寸={tpl.shape[1]}x{tpl.shape[0]} -> {fn}")
            break
        else:
            print(f"{name}: 未找到可用字符,请检查截图")
