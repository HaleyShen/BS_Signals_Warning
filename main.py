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
import socket



# 后台/重定向运行时控制台可能是 GBK,强制 UTF-8 防止 emoji 打印崩溃
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# 初始化语音
speaker = win32com.client.Dispatch("SAPI.SpVoice")
speaker.Rate = 0  # 语速 -10 ~ 10

# 截图区域（请务必改成你自己的屏幕坐标）
# 获取主机名
#Latitue 7320    DESKTOP-1MJOOUE
#Precision 7740  DESKTOP-LDQ260P
hostName = socket.gethostname()

is_primary_screen = True  # 设置为 True 表示使用主屏幕截图，False 表示使用副屏幕截图

# 设置监控屏幕区域和模板匹配参数
with mss.MSS() as sct:
    if hostName == "DESKTOP-LDQ260P":
        if is_primary_screen:
            prefix = "precision_primary"
            MONITOR_REGION = {"top": 112, "left": 0, "width": 3840, "height": 1896}  # 与 MONITOR_REGION 一致
            MATCH_THRESHOLD = 0.65  # 高分辨率屏幕可调高,避免误报,匹配分数阈值(0~1)。真信号一般>0.85,褪色信号可低至0.60,杂波一般<0.50
            NMS_RADIUS = 20         # 同一信号的去重半径(像素)
        else:
            prefix = "precision_secondary"
            MONITOR_REGION = {"top": 70, "left": 3840, "width": 1920, "height": 918}  # 与 MONITOR_REGION 一致
            MATCH_THRESHOLD = 0.65  # 高分辨率屏幕可调高,避免误报,匹配分数阈值(0~1)。真信号一般>0.85,褪色信号可低至0.60,杂波一般<0.50
            NMS_RADIUS = 20         # 同一信号的去重半径(像素)
    elif hostName == "DESKTOP-1MJOOUE":
        if is_primary_screen:
            prefix = "latitude_primary"
            MONITOR_REGION = {"top": 56, "left": 0, "width": 1920, "height": 1092}  # 与 MONITOR_REGION 一致
            MATCH_THRESHOLD = 0.58  # 低分辨率屏幕可调低,避免漏报,匹配分数阈值(0~1)。真信号一般>0.85,褪色信号可低至0.60,杂波一般<0.50
            NMS_RADIUS = 10         # 同一信号的去重半径(像素)
        else:
            prefix = "latitude_secondary"
            MONITOR_REGION = {"top": 70, "left": 1920, "width": 1920, "height": 918}  # 与 MONITOR_REGION 一致
            MATCH_THRESHOLD = 0.65  # 低分辨率屏幕可调低,避免漏报,匹配分数阈值(0~1)。真信号一般>0.85,褪色信号可低至0.60,杂波一般<0.50
            NMS_RADIUS = 20         # 同一信号的去重半径(像素)

# 网格划分: M行N列, 区域序号按行分配 0,1,2,...
GRID_ROWS = 3
GRID_COLS = 4

# 股票名称与股票代码列表: 成员依次对应网格序号 0,1,2,..., 可自定义修改
# 列表长度不足时,超出部分的序号仍按"序号N"播报
stockName_list=['北方华创','常山北明','创业板指数','烽火通信','瑞芯微','深科技','四川长虹','拓维信息','张江高科','浙大网新','中京电子']
stockCode_list=['sz002371','sz000158','sz159381','sh600498','sh603893','sz000021','sh600839','sz002261','sh600895','sh600797','sz002579']

# 行情数据源: "tx" = 腾讯, "sina" = 新浪, 改这一个变量即可切换
DATA_SOURCE = "tx"

if DATA_SOURCE == "tx":
    import getStockInfo_tx as quote_module
elif DATA_SOURCE == "sina":
    import getStockInfo_sina as quote_module
else:
    raise SystemExit(f"❌ 未知数据源 {DATA_SOURCE!r}, 可选: 'tx' / 'sina'")

def get_quotes():
    """统一行情入口: 传入股票列表, 返回每只股票的最新价/当前涨幅/分时均价/分时均价涨幅/乖离值"""
    return quote_module.get_stock_info(stockCode_list, stockName_list)

# Bark 推送配置(iOS): 填上你 Bark App 里的 Key, 留空则不推送
BARK_SERVER = "https://api.day.app"  # 自建服务器就改成你的地址
BARK_KEY = "vhkB4Fg2KH5hKFRJpjEmKL"

# 行情阈值预警参数(与画面信号预警相互独立)
MA_CROSS_ALERT_ENABLED = True  # 现价与分时均价金叉/死叉预警的单独开关(与涨跌幅/乖离预警互相独立)
PRICE_ALERT_ENABLED = True  # 总开关: False 则关闭涨跌幅/乖离预警
PCT_UP_THRESHOLD = 5.0      # 涨幅上穿该值(%)预警: 从小于5%涨到大于5%
PCT_DOWN_THRESHOLD = -5.0   # 跌幅下穿该值(%)预警: 从大于-5%跌到小于-5%
BIAS_UP_THRESHOLD = 3.0     # 乖离上穿该值(百分点)预警: 从小于3%涨到大于3%
BIAS_DOWN_THRESHOLD = -3.0  # 乖离下穿该值(百分点)预警: 从大于-3%跌到小于-3%

def load_template(path):
    tpl = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if tpl is None:
        raise SystemExit(f"❌ 找不到模板文件 {path}，请先运行: python make_templates.py")
    return (tpl > 0).astype(np.uint8)

# 红"卖"、绿"买"模板（由 make_templates.py 生成）
TEMPLATES = {"买入": load_template(f"{prefix}_tpl_buy.png"), "卖出": load_template(f"{prefix}_tpl_sell.png")}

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
        title = "行情预警"
    def _send():
        try:
            if title!="行情预警": 
                url = (f"{BARK_SERVER}/{BARK_KEY}/"
                   f"{urllib.parse.quote(title)}/{urllib.parse.quote(text)}?sound=telegraph&call=1")
            else:
                url = (f"{BARK_SERVER}/{BARK_KEY}/"
                   f"{urllib.parse.quote(title)}/{urllib.parse.quote(text)}?sound=alarm&call=1")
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

# 上一轮行情 {代码: 行字典}, 用于判断阈值是否被穿越; 首次获取只作基线, 不报警
last_quote_rows = {}

def check_quote_alerts():
    """
    行情阈值穿越预警(独立于画面信号预警), 两组功能各自有开关:
      PRICE_ALERT_ENABLED 控制: 涨幅上穿/跌幅下穿/乖离双向穿越
      MA_CROSS_ALERT_ENABLED 控制: 现价上穿分时均价(金叉)/下穿分时均价(死叉)
    每轮先与上一轮数据比较, 只有"穿越"瞬间才报一次, 已越过阈值后的继续波动不重复报
    """
    global last_quote_rows
    rows = get_quotes()
    msgs = []
    for r in rows:
        prev = last_quote_rows.get(r["code"])
        if prev is None:
            continue
        if PRICE_ALERT_ENABLED and r["pct"] is not None and prev["pct"] is not None:
            # 涨幅上穿(如 4.8% -> 5.2%)
            if prev["pct"] < PCT_UP_THRESHOLD <= r["pct"]:
                msgs.append(f"{r['name']}涨幅超过{PCT_UP_THRESHOLD:g}%，当前{r['pct']:.2f}%")
            # 跌幅下穿(如 -4.9% -> -5.1%)
            if prev["pct"] > PCT_DOWN_THRESHOLD >= r["pct"]:
                msgs.append(f"{r['name']}跌幅超过{PCT_DOWN_THRESHOLD:g}%，当前{r['pct']:.2f}%")
            # 乖离上穿(如 2.8 -> 3.2)
            if prev["bias"] is not None and r["bias"] is not None \
                    and prev["bias"] < BIAS_UP_THRESHOLD <= r["bias"]:
                msgs.append(f"{r['name']}乖离超过{BIAS_UP_THRESHOLD:g}%，当前{r['bias']:.2f}")
            # 乖离下穿(如 -2.8 -> -3.2)
            if prev["bias"] is not None and r["bias"] is not None \
                    and prev["bias"] > BIAS_DOWN_THRESHOLD >= r["bias"]:
                msgs.append(f"{r['name']}乖离跌破{BIAS_DOWN_THRESHOLD:g}%，当前{r['bias']:.2f}")
        # 现价与分时均价金叉/死叉: 上一轮的现价在均价下方(含持平), 这轮转到上方 = 金叉; 反之为死叉
        if MA_CROSS_ALERT_ENABLED and None not in (prev["price"], prev["avg_price"], r["price"], r["avg_price"]):
            if prev["price"] <= prev["avg_price"] and r["price"] > r["avg_price"]:
                msgs.append(f"{r['name']}现价上穿分时均价，金叉，最新价{r['price']:.2f}")
            elif prev["price"] >= prev["avg_price"] and r["price"] < r["avg_price"]:
                msgs.append(f"{r['name']}现价下穿分时均价，死叉，最新价{r['price']:.2f}")
    last_quote_rows = {r["code"]: r for r in rows}
    if msgs:
        speak("!\n".join(dict.fromkeys(msgs)) + "！")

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

def scan_screen(alert=True):
    """扫描一帧画面。alert=False 时只更新基线不报警(用于启动初始化)。"""
    global last_signals
    t0 = time.time()
    with mss.MSS() as sct:
        img = np.asarray(sct.grab(MONITOR_REGION))[:, :, :3]  # BGRA -> BGR

    masks = color_masks(img)
    # cv2.imwrite(f"{prefix}_mask_sell.png", masks["卖出"] * 255)
    # cv2.imwrite(f"{prefix}_mask_buy.png", masks["买入"] * 255)
    current_signals = {sig: find_signal_positions(masks[sig], tpl)
                       for sig, tpl in TEMPLATES.items()}

    # --- 核心比对逻辑 ---
    new_found = []  # (区域序号, 信号类型)

    #如果只要检测买入信号，则注释掉“卖出”循环即可
    for sig_type in ["卖出","买入"]:
        for new_pos in current_signals[sig_type]:
            # 检查这个新坐标，在旧记录中是否存在
            if is_new_position(new_pos, last_signals[sig_type]):
                idx = pos_to_cell_index(new_pos)
                new_found.append((idx, sig_type))
                if alert:
                    print(f"✨ 发现新 {sig_type} 信号，位置: {new_pos}，区域: {cell_name(idx)}(序号{idx})")

    # 触发语音预警(先报卖出、再报买入, 各自按区域序号从小到大)
    if new_found and alert:
        type_order = {"卖出": 0, "买入": 1}
        new_found.sort(key=lambda x: (type_order[x[1]], x[0]))
        alert_msgs = [f"{cell_name(idx)}{sig_type}信号出现" for idx, sig_type in new_found]
        # 同一区域同方向只报一次
        speak_msg = "!\n".join(dict.fromkeys(alert_msgs)) + "！"
        speak(speak_msg)
    elif new_found:
        print(f"📌 初始画面已有 {len(new_found)} 个信号，仅设为基线，不报警")

    # 更新记录（以当前画面为准，旧信号消失就让它消失）
    last_signals = current_signals
    print(f"⏱️ 扫描完成(耗时{time.time()-t0:.1f}秒)。当前画面: 买入 {len(current_signals['买入'])}个, 卖出 {len(current_signals['卖出'])}个")
    


if __name__ == "__main__":
    print("🚀 监控已启动，按 'esc' 键停止。")

    # 启动时打印一次行情快照, 验证所选数据源可用; 获取失败不影响监控
    try:
        rows = get_quotes()
        print(f"📈 行情快照({DATA_SOURCE}数据源)  {time.strftime('%Y-%m-%d %H:%M:%S')}")
        for r in rows:
            print(f"  {r['name']}({r['code']}): 最新价 {r['price']}, 涨幅 {r['pct']:.2f}%, "
                  f"分时均价 {r['avg_price']}, 均价涨幅 {r['avg_pct']:.2f}%, 乖离 {r['bias']:+.2f}")
    except Exception as e:
        print(f"⚠️ 行情获取失败: {e}")

    # 第一次运行先初始化画面状态，避免刚启动就狂叫
    scan_screen(alert=False)

    while True:
        if keyboard.is_pressed('esc'):
            print("🛑 监控已停止。")
            break
        try:
            time.sleep(10)
            scan_screen()
            # 行情阈值预警(涨跌幅/乖离 + 金叉死叉, 两组各自开关); 失败不影响画面监控
            if PRICE_ALERT_ENABLED or MA_CROSS_ALERT_ENABLED:
                try:
                    check_quote_alerts()
                except Exception as e:
                    print(f"⚠️ 行情预警出错: {e}")
        except Exception as e:
            print(f"⚠️ 扫描出错: {e}")
  