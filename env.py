"""env.py - يقرأ ملف .env (إن وجد) ويحط قيمه بمتغيرات البيئة، بدون مكتبات إضافية.

مثال محتوى .env:
    GEMINI_API_KEY=المفتاح
متغيرات النظام الموجودة أصلاً ما تنغلب.
"""

import os
from pathlib import Path


def load_env(path=None):
    path = Path(path) if path else Path(__file__).with_name(".env")
    loaded = {}
    if not path.exists():
        return loaded
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded
