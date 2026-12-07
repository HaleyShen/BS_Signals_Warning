# -*- coding: utf-8 -*-
"""
批量获取股票实时行情:
  最新价 / 当前涨幅(相对昨收) / 分时均价(累计成交额÷累计成交量) / 分时均价涨幅 / 当前乖离(当前涨幅-均价涨幅)
数据源: 腾讯行情接口(qt.gtimg.cn), 全部股票一次 HTTP 请求完成, 仅依赖标准库
"""
import sys
import time
import urllib.request

# 后台/重定向运行时控制台可能是 GBK,强制 UTF-8 防止中文打印崩溃
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# 股票名称与股票代码列表: 成员依次对应网格序号 0,1,2,..., 可自定义修改
# 代码需带市场前缀: 沪市 sh, 深市 sz (如 sh603823 / sz002371)
# 列表长度不足时,超出部分的序号仍按"序号N"播报
stockName_list=['百合花','北方华创','超声电子','创业板指数','电科数字','海能达','金健米业','瑞芯微','盛剑科技','中京电子']
stockCode_list=['sh603823','sz002371','sz000823','sz159381','sh600850','sz002583','sh600127','sh603893','sh603324','sz002579']

QUOTE_URL = "https://qt.gtimg.cn/q="

# 绕过系统代理直连: 本机代理软件没在运行时, urlopen 会报 WinError 10061
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def _to_float(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return 0.0

def fetch_quotes(codes):
    """一次请求批量拉取行情, 返回 {带前缀代码: 原始字段列表}。接口字段为 GBK 编码、~ 分隔。"""
    q = ",".join(codes)
    req = urllib.request.Request(QUOTE_URL + q, headers={"User-Agent": "Mozilla/5.0"})
    text = _opener.open(req, timeout=8).read().decode("gbk", errors="replace")
    raw = {}
    for seg in text.split(";"):
        seg = seg.strip()
        if "=" not in seg:
            continue
        var, data = seg.split("=", 1)
        var = var.strip()                    # 形如 v_sh603823
        if not var.startswith("v_"):
            continue
        raw[var[2:]] = data.strip().strip('"').split("~")  # 去掉 v_ 前缀, 带市场前缀的代码作 key
    return raw

def get_stock_info(codes=None, names=None):
    """
    统一行情接口: 传入带市场前缀的代码列表(codes)与可选名称列表(names),
    按 codes 顺序返回行情字典列表, 每项:
      name/code/price(最新价)/pct(当前涨幅%)/avg_price(分时均价)/avg_pct(均价涨幅%)/bias(乖离,百分点)
    停牌或无成交时数值字段为 None。不传参数时使用模块顶部默认股票列表。
    """
    if codes is None:
        codes = stockCode_list
    if names is None:
        names = stockName_list
    raw = fetch_quotes(codes)
    rows = []
    for i, code in enumerate(codes):
        name = names[i] if i < len(names) else f"序号{i}"
        row = {"name": name, "code": code, "price": None, "pct": None,
               "avg_price": None, "avg_pct": None, "bias": None}
        f = raw.get(code)
        # 字段位置(腾讯接口): 1名称 3最新价 4昨收 36成交量(手) 37成交额(万元)
        if f and len(f) > 37:
            price, prev_close = _to_float(f[3]), _to_float(f[4])
            volume, amount = _to_float(f[36]), _to_float(f[37])
            if price > 0 and prev_close > 0:
                row["price"] = price
                row["pct"] = (price - prev_close) / prev_close * 100
                if volume > 0:
                    avg = amount * 100 / volume  # 万元*10000 / (手*100) = 万元*100/手
                    row["avg_price"] = avg
                    row["avg_pct"] = (avg - prev_close) / prev_close * 100
                    row["bias"] = row["pct"] - row["avg_pct"]
        rows.append(row)
    return rows

def _pad(s, width):
    """按显示宽度对齐(中文占 2 格)"""
    w = sum(2 if ord(c) > 127 else 1 for c in s)
    return s + " " * max(width - w, 0)

def _fmt(v, nd=2, sign=False):
    if v is None:
        return "--"
    return f"{v:+.2f}" if sign else f"{v:.{nd}f}"

def main():
    print(f"📈 行情快照(腾讯数据源)  {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(_pad("名称", 10) + _pad("代码", 9)
          + f"{'最新价':>9}{'当前涨幅':>9}{'分时均价':>9}{'均价涨幅':>9}{'当前乖离':>9}")
    for r in get_stock_info():
        print(_pad(r["name"], 10) + _pad(r["code"], 9)
              + f"{_fmt(r['price'], 3):>9}{_fmt(r['pct'], sign=True) + '%':>9}"
              + f"{_fmt(r['avg_price'], 3):>9}{_fmt(r['avg_pct'], sign=True) + '%':>9}"
              + f"{_fmt(r['bias'], sign=True):>9}")

if __name__ == "__main__":
    main()
