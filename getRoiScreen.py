#截图的时候需要使用大图，不是多股同列显示

import mss, mss.tools
import socket
# 获取主机名
#Latitue 7320    DESKTOP-1MJOOUE
#Precision 7740  DESKTOP-LDQ260P
hostName = socket.gethostname()

with mss.MSS() as sct:
    if hostName == "DESKTOP-1MJOOUE":
        img = sct.grab({"top": 0, "left": 56, "width": 1920, "height": 1204})  # 与 MONITOR_REGION 一致
        mss.tools.to_png(img.rgb, img.size, output="_diag.png")
    elif hostName == "DESKTOP-LDQ260P":
        img = sct.grab({"top": 0, "left": 112, "width": 3840, "height": 2008})  # 与 MONITOR_REGION 一致
        mss.tools.to_png(img.rgb, img.size, output="_diag.png")
    

