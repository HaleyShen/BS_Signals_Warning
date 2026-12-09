#截图的时候需要使用大图，不是多股同列显示

import mss, mss.tools
import socket

#下面的代码是测试主副屏幕的监控区域
with mss.MSS() as sct:
    region = sct.monitors[0]  # 扩展屏实际区域，对齐方式变了也不怕
    print(f"扩展屏实际区域: {region}")
    region2 = sct.monitors[1]  # 扩展屏实际区域，对齐方式变了也不怕
    print(f"扩展屏实际区域: {region2}")
    region3 = sct.monitors[2]  # 扩展屏实际区域，对齐方式变了也不怕
    print(f"扩展屏实际区域: {region3}")


# 获取主机名
#Latitue 7320    DESKTOP-1MJOOUE
#Precision 7740  DESKTOP-LDQ260P
hostName = socket.gethostname()

is_primary_screen = False  # 设置为 True 表示使用主屏幕截图，False 表示使用副屏幕截图

with mss.MSS() as sct:
    if hostName == "DESKTOP-LDQ260P":
        if is_primary_screen:
            prefix = "precision_primary"
            img = sct.grab({"top": 112, "left": 0, "width": 3840, "height": 1896})  # 与 MONITOR_REGION 一致
            mss.tools.to_png(img.rgb, img.size, output=f"{prefix}_candidate.png")
        else:
            prefix = "precision_secondary"
            img = sct.grab({"top": 70, "left": 3840, "width": 1920, "height": 918})  # 与 MONITOR_REGION 一致
            mss.tools.to_png(img.rgb, img.size, output=f"{prefix}_candidate.png")

    elif hostName == "DESKTOP-1MJOOUE":
        if is_primary_screen:
            prefix = "latitude_primary"
            img = sct.grab({"top": 56, "left": 0, "width": 1920, "height": 1092})  # 与 MONITOR_REGION 一致
            mss.tools.to_png(img.rgb, img.size, output=f"{prefix}_candidate.png")
        else:
            prefix = "latitude_secondary"
            img = sct.grab({"top": 70, "left": 1920, "width": 1920, "height": 918})  # 与 MONITOR_REGION 一致
            mss.tools.to_png(img.rgb, img.size, output=f"{prefix}_candidate.png")   

