# -*- coding: utf-8 -*-
import sys
import time
import cv2
import numpy as np
import mss
import keyboard
import threading
import urllib.parse
import urllib.request
import win32com.client



# 后台/重定向运行时控制台可能是 GBK,强制 UTF-8 防止 emoji 打印崩溃
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# 初始化语音
speaker = win32com.client.Dispatch("SAPI.SpVoice")
speaker.Rate = 0  # 语速 -10 ~ 10

# 截图区域（请务必改成你自己的屏幕坐标）
#latitude big
# MONITOR_REGION = {"top": 0, "left": 112, "width": 3840, "height": 2008}
#latitude small
#MONITOR_REGION = {"top": 0, "left": 56, "width": 1920, "height": 1204}

# 网格划分: M行N列, 区域序号按行分配 0,1,2,...
GRID_ROWS = 3
GRID_COLS = 4

# 股票名称与股票代码列表: 成员依次对应网格序号 0,1,2,..., 可自定义修改
# 列表长度不足时,超出部分的序号仍按"序号N"播报
stockName_list=['百合花','北方华创','超声电子','创业板指数','电科数字','海能达','金健米业','瑞芯微','盛剑科技','中京电子']
stockCode_list=['sh603823','sz002371','sz000823','sz159381','sh600850','sz002583','sh600127','sh603893','sh603324','sz002579']

# Bark 推送配置(iOS): 填上你 Bark App 里的 Key, 留空则不推送
BARK_SERVER = "https://api.day.app"  # 自建服务器就改成你的地址
BARK_KEY = "vhkB4Fg2KH5hKFRJpjEmKL"

# 模板匹配参数
MATCH_THRESHOLD = 0.65  # 匹配分数阈值(0~1)。真信号一般>0.85,杂波一般<0.45
NMS_RADIUS = 20         # 同一信号的去重半径(像素)

def load_template(path):
    tpl = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if tpl is None:
        raise SystemExit(f"❌ 找不到模板文件 {path}，请先运行: python make_templates.py")
    return (tpl > 0).astype(np.uint8)

# 红"卖"、绿"买"模板（由 make_templates.py 生成）
TEMPLATES = {"买入": load_template("tpl_buy.png"), "卖出": load_template("tpl_sell.png")}

# 记录上一轮的信号坐标字典
# 格式: { "买入": [(x1, y1), (x2, y2)], "卖出": [(x3, y3)] }
last_signals = {"买入": [], "卖出": []}

def bark_push(text):
    """把播报内容通过 Bark 推送到手机。后台线程发送,失败只打印,不影响监控。"""
    if not BARK_KEY:
        return
    # 根据信号类型生成标题: 只有卖出->卖出预警, 只有买入->买入预警, 都有->买卖预警
    has_sell, has_buy = "卖出" in text, "买入" in text
    if has_sell and has_buy:
        title = "买卖预警"
    elif has_sell:
        title = "卖出预警"
    elif has_buy:
        title = "买入预警"
    else:
        title = "信号预警"
    def _send():
        try:
            url = (f"{BARK_SERVER}/{BARK_KEY}/"
                   f"{urllib.parse.quote(title)}/{urllib.parse.quote(text)}?sound=telegraph&call=1")
            # 绕过系统代理直连: 本机代理软件(127.0.0.1:7078)没在运行时, urlopen 会报 WinError 10061
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            opener.open(url, timeout=5)
        except Exception as e:
            print(f"⚠️ Bark推送失败: {e}")
    threading.Thread(target=_send, daemon=True).start()

def speak(text):
    print(f"🔊 {text}")
    speaker.Speak(text, 1)  # 1 = 异步标志,调用后立即返回,声音后台播放
    bark_push(text)

def is_new_position(new_pos, old_positions, threshold=10):
    """
    判断新坐标是否是一个“新位置”。
    threshold: 像素阈值。如果新旧坐标距离小于10像素，认为是同一个位置（容忍轻微抖动）
    """
    for old_pos in old_positions:
        # 计算两点之间的直线距离
        distance = ((new_pos[0] - old_pos[0])**2 + (new_pos[1] - old_pos[1])**2)**0.5
        if distance < threshold:
            return False # 距离太近，属于同一个旧信号
    return True # 距离很远，是新信号

def pos_to_cell_index(pos):
    """
    把信号坐标映射到网格序号。
    区域按 GRID_ROWS 行 x GRID_COLS 列划分,序号按行编号: 0,1,2,...
    """
    cell_w = MONITOR_REGION["width"] / GRID_COLS
    cell_h = MONITOR_REGION["height"] / GRID_ROWS
    col = min(int(pos[0] / cell_w), GRID_COLS - 1)
    row = min(int(pos[1] / cell_h), GRID_ROWS - 1)
    return row * GRID_COLS + col

def cell_name(idx):
    """网格序号对应的名称; stockName_list 未覆盖的序号回退为"序号N"。"""
    if 0 <= idx < len(stockName_list):
        return stockName_list[idx]
    return f"序号{idx}"

def color_masks(img):
    """颜色分割: 宽松阈值提取纯红/纯绿像素(与 make_templates.py 保持一致)"""
    b, g, r = img[:, :, 0].astype(np.int16), img[:, :, 1].astype(np.int16), img[:, :, 2].astype(np.int16)
    return {
        "买入": ((g > 120) & (g - r > 50) & (g - b > 50)).astype(np.uint8),
        "卖出": ((r > 120) & (r - g > 50) & (r - b > 50)).astype(np.uint8),
    }

def find_signal_positions(mask, tpl):
    """
    模板匹配定位所有信号。
    返回信号中心坐标列表;NMS 抑制同一信号的重叠匹配。
    """
    res = cv2.matchTemplate(mask, tpl, cv2.TM_CCOEFF_NORMED)
    th, tw = tpl.shape
    hits = []
    while True:
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val < MATCH_THRESHOLD:
            break
        x, y = max_loc
        hits.append((x + tw // 2, y + th // 2))
        # 把已命中位置附近的分值抹掉,避免同一信号重复命中
        cv2.rectangle(res, (x - NMS_RADIUS, y - NMS_RADIUS),
                      (x + NMS_RADIUS, y + NMS_RADIUS), -1, -1)
    return hits

def scan_screen():
    global last_signals
    t0 = time.time()
    with mss.MSS() as sct:
        img = np.asarray(sct.grab(MONITOR_REGION))[:, :, :3]  # BGRA -> BGR

    masks = color_masks(img)
    current_signals = {sig: find_signal_positions(masks[sig], tpl)
                       for sig, tpl in TEMPLATES.items()}

    # --- 核心比对逻辑 ---
    new_found = []  # (区域序号, 信号类型)

    for sig_type in ["卖出", "买入"]:
        for new_pos in current_signals[sig_type]:
            # 检查这个新坐标，在旧记录中是否存在
            if is_new_position(new_pos, last_signals[sig_type]):
                idx = pos_to_cell_index(new_pos)
                new_found.append((idx, sig_type))
                print(f"✨ 发现新 {sig_type} 信号，位置: {new_pos}，区域: {cell_name(idx)}(序号{idx})")

    # 触发语音预警(先报卖出、再报买入, 各自按区域序号从小到大)
    if new_found:
        type_order = {"卖出": 0, "买入": 1}
        new_found.sort(key=lambda x: (type_order[x[1]], x[0]))
        alert_msgs = [f"{cell_name(idx)}{sig_type}信号出现" for idx, sig_type in new_found]
        # 同一区域同方向只报一次
        speak_msg = "，".join(dict.fromkeys(alert_msgs)) + "！"
        speak(speak_msg)

    # 更新记录（以当前画面为准，旧信号消失就让它消失）
    last_signals = current_signals
    print(f"⏱️ 扫描完成(耗时{time.time()-t0:.1f}秒)。当前画面: 买入 {len(current_signals['买入'])}个, 卖出 {len(current_signals['卖出'])}个")

if __name__ == "__main__":
    print("🚀 监控已启动，按 'esc' 键停止。")
    # 第一次运行先初始化画面状态，避免刚启动就狂叫
    scan_screen()

    while True:
        if keyboard.is_pressed('esc'):
            print("🛑 监控已停止。")
            break
        try:
            time.sleep(10)
            scan_screen()
        except Exception as e:
            print(f"⚠️ 扫描出错: {e}")
