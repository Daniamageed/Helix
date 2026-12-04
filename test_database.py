"""test_database.py - اختبار بدون إنترنت وبدون لمس قاعدتج الحقيقية.

يستخدم قاعدة مؤقتة تنحذف بعد الاختبار، وردود API مُحاكاة (بس للاختبار).
شغليه بـ:  python test_database.py
"""

import os
import tempfile

tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp.name}"

import database as db  # noqa: E402
import catalog  # noqa: E402


class FakeResponse:
    def __init__(self, status=200, data=None):
        self.status_code, self._data = status, data or {}

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


calls = []


def fake_get(url, params=None, timeout=None):
    calls.append(url)
    if "rxnav" in url:
        return FakeResponse(data={"minConceptGroup": {"minConcept": [
            {"rxcui": "161", "name": "Acetaminophen", "tty": "IN"},
            {"rxcui": "1191", "name": "Aspirin", "tty": "IN"},
        ]}})
    if "Acetaminophen" in params["search"]:
        return FakeResponse(data={"results": [{
            "indications_and_usage": ["For temporary relief of pain and fever."],
            "warnings": ["Liver warning."]}]})
    return FakeResponse(status=404)


catalog.requests.get = fake_get

try:
    db.init_db()

    # الكتالوج
    assert catalog.sync_catalog() == 2
    assert db.count_drugs() == 2
    assert [d["name"] for d in db.search_drugs("asp")] == ["Aspirin"]

    # معلومات openFDA تنجلب مرة وحدة وتنخزن
    info = catalog.get_drug_info("acetaminophen")
    assert "pain" in info["uses"]
    n = len(calls)
    assert catalog.get_drug_info("Acetaminophen")["source"] == "openFDA"
    assert len(calls) == n, "المفروض ينقرأ من القاعدة بدون API"
    assert catalog.get_drug_info("Aspirin") is None          # 404
    assert catalog.get_drug_info("NotInCatalog") is None

    # أدوية المستخدم
    drug = db.get_drug_by_name("Acetaminophen")
    mid = db.add_medicine("Acetaminophen", "500mg", ["08:00", "20:00"], 7, drug_id=drug["id"])
    assert db.take_dose(mid) == 6
    assert db.take_dose(mid) == 5
    assert len(db.dose_history()) == 2
    assert [m["name"] for m in db.low_stock()] == ["Acetaminophen"]
    assert len(db.medicines_due_at("08:00")) == 1
    assert db.medicines_due_at("09:00") == []
    db.update_quantity(mid, 30)
    assert db.low_stock() == []

    # التحقق من الأخطاء
    for bad in (lambda: db.add_medicine("x", "1", ["25:99"], 5),
                lambda: db.add_medicine("", "1", ["08:00"], 5),
                lambda: db.add_medicine("x", "1", ["08:00"], -1)):
        try:
            bad()
            raise SystemExit("المفروض يطلع خطأ")
        except ValueError:
            pass

    assert db.delete_medicine(mid) is True
    assert db.dose_history() == []          # السجل انحذف معاه
    print("✅ كل الاختبارات نجحت")
finally:
    os.unlink(tmp.name)
