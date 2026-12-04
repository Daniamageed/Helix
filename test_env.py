"""test_env.py - اختبار قراءة ملف .env"""
import os
import tempfile

from env import load_env

with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False, encoding="utf-8") as f:
    f.write('# تعليق\nMR_TEST_KEY="abc123"\nMR_EMPTY=\nMR_KEEP=from_file\nbad line\n')
    path = f.name
try:
    os.environ["MR_KEEP"] = "from_system"
    loaded = load_env(path)
    assert os.environ["MR_TEST_KEY"] == "abc123"
    assert "MR_EMPTY" not in os.environ              # القيمة الفاضية تتجاهل
    assert os.environ["MR_KEEP"] == "from_system"    # متغيرات النظام أقوى
    assert loaded == {"MR_TEST_KEY": "abc123"}
    assert load_env("/nonexistent/.env") == {}
    print("✅ اختبار .env نجح")
finally:
    os.unlink(path)
