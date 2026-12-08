"""从 fastapi-blog/.env 复制智谱 key 到 cooking-agent/.env（VISION 配置）+ 测试 vision API"""
import re
from pathlib import Path

SRC = Path(r"C:\Users\zzy\.openclaw\workspace\fastapi-blog\.env")
DST = Path("C:/Users/zzy/Desktop/agent/cooking-agent/.env")

src_text = SRC.read_text(encoding="utf-8")
dst_text = DST.read_text(encoding="utf-8") if DST.exists() else ""

# 提取智谱 key
m = re.search(r"FALLBACK_CHAT_API_KEY=(.+)", src_text)
key = m.group(1).strip() if m else ""
base = re.search(r"FALLBACK_CHAT_BASE_URL=(.+)", src_text)
base_url = base.group(1).strip() if base else "https://open.bigmodel.cn/api/paas/v4"

if not key:
    print("❌ 未找到智谱 key")
else:
    # 写入 cooking-agent/.env（幂等）
    for line_name, value in [("VISION_API_KEY", key), ("VISION_BASE_URL", base_url),
                             ("VISION_MODEL", "glm-4v-flash")]:
        pattern = re.compile(rf"^{line_name}=.*$", re.M)
        if pattern.search(dst_text):
            dst_text = pattern.sub(f"{line_name}={value}", dst_text)
        else:
            dst_text += f"\n{line_name}={value}"
    DST.write_text(dst_text, encoding="utf-8")
    print("✅ 智谱 key 已配置到 cooking-agent/.env (VISION_API_KEY)")
