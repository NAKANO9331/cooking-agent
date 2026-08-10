# 结构化菜谱 Schema（MVP 阶段①：消库存与菜谱推荐）
# 每道菜一个 JSON 文件，data/recipes/<id>.json
# 字段说明见注释。所有食材/调料必须量化（禁止"少许/适量"）

SCHEMA_VERSION = "1.0"

RECIPE_SCHEMA_EXAMPLE = {
    "id": "recipe_001",                # 唯一 ID
    "title": "番茄炒鸡蛋",              # 菜名
    "description": "经典快手菜，酸甜开胃",  # 一句话特色
    "cuisine": "家常菜",               # 菜系/分类
    "prep_time_minutes": 5,            # 备菜分钟
    "cook_time_minutes": 8,            # 烹饪分钟
    "difficulty": "简单",              # 简单|中等|困难
    "calories_kcal": 320,              # 整道菜估算热量
    "appliances_needed": ["平底锅", "燃气灶"],  # 所需设备
    "servings": 2,                     # 份量（人份）
    "ingredients": [                   # 主食材（不含调料）
        {"name": "西红柿", "amount": "200", "unit": "g", "category": "蔬菜"},
        {"name": "鸡蛋", "amount": "2", "unit": "个", "category": "蛋类"}
    ],
    "seasonings": [                    # 调料
        {"name": "盐", "amount": "3", "unit": "g"},
        {"name": "食用油", "amount": "15", "unit": "ml"},
        {"name": "白糖", "amount": "5", "unit": "g", "optional": True}  # optional=可有可无
    ],
    "steps": [                         # 步骤（含定时器）
        {"step_number": 1, "title": "食材准备",
         "instruction": "西红柿切滚刀块，鸡蛋打散。",
         "timer_seconds": 0, "tip": "西红柿切小块更容易出汁"},
        {"step_number": 2, "title": "炒鸡蛋",
         "instruction": "热锅下10ml油，倒入蛋液快速划散，凝固即盛出。",
         "timer_seconds": 90, "tip": "油温高一点更蓬松"}
    ],
    "nutrition_highlights": {          # 每份营养
        "protein_g": 14, "carbs_g": 10, "fat_g": 18
    },
    "substitutions": [                 # 食材代换（阶段③用，先留字段）
        {"ingredient": "白糖", "replace_with": "可用少量蜂蜜替代"}
    ],
    "tags": ["快手菜", "下饭", "低卡"],   # 检索标签
    "source": "手工整理/《四季家常菜》",     # 来源标注
    "verified": True                   # 是否人工校验过数据
}
