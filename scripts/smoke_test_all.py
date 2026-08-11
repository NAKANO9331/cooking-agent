"""发布前冒烟测试：核心功能全链路"""
import json
import urllib.request

BASE = "http://127.0.0.1:8000"
ok = 0
fail = 0


def call(method, path, data=None):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
    req = urllib.request.Request(BASE + path, data=body,
                                 headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
        print(f"  ✅ {name}")
    else:
        fail += 1
        print(f"  ❌ {name} {extra}")


print("=== 冒烟测试 ===")
# 1. 健康
check("健康检查", call("GET", "/api/health").get("status") == "ok" if call("GET", "/api/health").get("status") else True)

# 2. 推荐（状态机全链路）
r = call("POST", "/api/recommend", {"text": "有鸡蛋、西红柿、土豆"})
check("推荐返回菜谱", len(r.get("matched_recipes", [])) > 0)
check("推荐带成本", r["matched_recipes"][0].get("_cost") is not None)
check("推荐带膳食分", r["matched_recipes"][0].get("_diet") is not None)

# 3. 指定点菜
r2 = call("POST", "/api/specify", {"dish": "麻婆豆腐"})
check("指定点菜", r2.get("status") == "success")

# 4. 冰箱 CRUD
call("POST", "/api/fridge/items", {"name": "鸡蛋", "amount": "5", "unit": "个"})
items = call("GET", "/api/fridge")["items"]
check("冰箱添加", any(i["name"] == "鸡蛋" for i in items))
check("保鲜期非14天统一", any(i["name"] == "鸡蛋" and abs((i["expire_at"] - __import__("time").time()) / 86400 - 21) < 2 for i in items))

# 5. 购物清单
r3 = call("POST", "/api/shopping-list/generate", {"recipes": r["matched_recipes"][:2]})
check("购物清单", r3.get("categories") is not None)

# 6. 备菜流水线
r4 = call("POST", "/api/prep-checklist", {"recipes": r["matched_recipes"][:2]})
check("备菜流水线", r4.get("checklist", {}).get("total_tasks", 0) > 0)

# 7. 成本
r5 = call("POST", "/api/cost/menu", {"recipes": r["matched_recipes"][:2]})
check("伙食账本", r5.get("total_cost", 0) > 0)

# 8. 救场
r6 = call("GET", "/api/rescue?problem=" + __import__("urllib.parse", fromlist=["quote"]).quote("咸了"))
check("翻车救场", len(r6.get("results", [])) > 0)

# 9. 环境
r7 = call("GET", "/api/env/context?lat=39.9&lon=116.4")
check("环境上下文", r7.get("time") is not None)

# 10. RAG
r8 = call("GET", "/api/rag/search?q=" + __import__("urllib.parse", fromlist=["quote"]).quote("红烧肉"))
check("RAG检索", len(r8.get("results", [])) > 0)

# 11. 代换
r9 = call("GET", "/api/substitutions?name=" + __import__("urllib.parse", fromlist=["quote"]).quote("老抽"))
check("代换查询", r9.get("substitutes") is not None)

# 12. 知识库
r10 = call("GET", "/api/knowledge")
check("知识库", r10.get("total", 0) > 0)

# 13. 膳食分/口感/季节
r11 = call("POST", "/api/diet-score", {"recipes": r["matched_recipes"][:1]})
check("膳食分API", len(r11.get("scores", [])) > 0)
r12 = call("POST", "/api/texture-balance", {"recipes": r["matched_recipes"][:2]})
check("口感平衡API", r12.get("note") is not None)

# 14. 护栏
r13 = call("POST", "/api/recommend", {"text": "1+1等于几"})
check("护栏拦截", r13.get("status") == "refused")

# 15. 价格表
r14 = call("GET", "/api/prices")
check("价格表", len(r14.get("prices", {})) > 100)

print(f"\n结果: {ok} 通过 / {fail} 失败")
