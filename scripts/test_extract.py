"""测试 _extract_json 多格式"""
import sys
sys.path.insert(0, ".")
from app.vision import _extract_json

cases = [
    '{"detected_ingredients":[{"name":"西红柿","amount":2,"unit":"个"}]}',
    '```json\n[{"name":"小龙虾","amount":1.3,"unit":"千克"}]\n```',
    '好的，识别结果：[{"name":"鸡蛋","amount":3,"unit":"个"}]',
    '{"detected_ingredients":[{"name":"土豆"}]}',
]
for c in cases:
    r = _extract_json(c)
    print(f"OK: {r is not None} → {str(r)[:80]}")
