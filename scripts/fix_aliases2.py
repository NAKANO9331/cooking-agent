"""修复 expand_aliases2 的检测逻辑后重跑"""
p = "scripts/expand_aliases2.py"
t = open(p, encoding="utf-8").read()

old = """ref = '    "蒜米": "大蒜", "蒜蓉": "大蒜", "蒜茸": "大蒜",'
if ref in t:
    print("上轮已插入，跳过")
else:
    anchor = '    "蒜米": "大蒜",'
    if anchor not in t:
        # 用上一轮插入的锚点
        last = '    "黑鱼片": "黑鱼", "鱼头汤": "高汤", "骨汤块": "高汤",'
        if last in t:
            t = t.replace(last, last + "\\n" + extra.rstrip("\\n"))
            open(p, "w", encoding="utf-8", newline="\\n").write(t)
            print("别名补漏完成")
        else:
            print("⚠️ 未找到插入点")
    else:
        print("已存在")"""

new = """ref = '    "干酵母": "酵母",'
if ref in t:
    print("本轮已插入，跳过")
else:
    last = '    "黑鱼片": "黑鱼", "鱼头汤": "高汤", "骨汤块": "高汤",'
    if last in t:
        t = t.replace(last, last + "\\n" + extra.rstrip("\\n"))
        open(p, "w", encoding="utf-8", newline="\\n").write(t)
        print("别名补漏完成")
    else:
        print("⚠️ 未找到插入点")"""

if old in t:
    t = t.replace(old, new)
    open(p, "w", encoding="utf-8", newline="\n").write(t)
    print("检测逻辑已修复")
else:
    print("未找到原文")
