# 从 recipe-ai/.env 复制完整 key 到本项目的 .env
# （chat 里显示的 key 是脱敏的，不能直接抄）
import shutil
from pathlib import Path

src = Path(r"C:\Users\zzy\.openclaw\workspace\recipe-ai\.env")
dst = Path(__file__).resolve().parent.parent / ".env"

if not dst.exists():
    if src.exists():
        shutil.copy(src, dst)
        print(f".env 已从 {src} 复制")
    else:
        print("未找到 recipe-ai/.env，请手动填写")
else:
    print(".env 已存在")
