"""验证食材保鲜期表"""
import sys
sys.path.insert(0, ".")
from app.fridge import _shelf_days

tests = [("鸡蛋", 21), ("鸡肉", 2), ("鸡胸肉", 2), ("猪肉", 4), ("西红柿", 5),
         ("菠菜", 4), ("土豆", 21), ("豆腐", 4), ("牛奶", 7), ("苹果", 30),
         ("草莓", 3), ("大米", 180), ("生抽", 365), ("虾仁", 2), ("西兰花", 5),
         ("未知食材XYZ", 14)]
ok = True
for name, expect in tests:
    got = _shelf_days(name)
    mark = "OK" if got == expect else f"≠{expect}"
    if got != expect:
        ok = False
    print(f"  {name}: {got} 天 [{mark}]")
print("\n全部通过" if ok else "\n有差异（检查表）")
