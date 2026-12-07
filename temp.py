import mss, mss.tools
with mss.MSS() as sct:
    img = sct.grab({"top": 0, "left": 56, "width": 1920, "height": 1204})  # 与 MONITOR_REGION 一致
    mss.tools.to_png(img.rgb, img.size, output="_diag.png")