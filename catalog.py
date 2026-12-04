"""catalog.py - يجيب بيانات أدوية حقيقية ويخزنها بالقاعدة

  RxNorm (NIH)  -> أسماء الأدوية (الكتالوج)
  openFDA       -> الاستخدامات والتحذيرات (تنجلب أول مرة وتتخزن)

التشغيل لمرة وحدة لتعبئة الكتالوج:
  python catalog.py
"""

import requests
from datetime import datetime  # noqa: F401  (للاستخدام المستقبلي)

import database as db

RXNAV_URL = "https://rxnav.nlm.nih.gov/REST/allconcepts.json"
OPENFDA_URL = "https://api.fda.gov/drug/label.json"
TIMEOUT = 30

DISCLAIMER = (
    "هذي معلومات عامة من مصادر أمريكية رسمية، وما تغني عن استشارة الطبيب أو الصيدلاني."
)


def sync_catalog(ttys=("IN",)):
    """يحمّل أسماء الأدوية من RxNorm ويخزنها. IN = المواد الفعالة (الأسماء العلمية).
    تكدرين تضيفين "BN" للأسماء التجارية. يرجع عدد الأدوية اللي وصلت."""
    r = requests.get(RXNAV_URL, params={"tty": " ".join(ttys)}, timeout=TIMEOUT)
    r.raise_for_status()
    concepts = r.json().get("minConceptGroup", {}).get("minConcept") or []
    rows = [
        (str(c["rxcui"]), c["name"], c.get("tty"))
        for c in concepts
        if c.get("rxcui") and c.get("name")
    ]
    db.upsert_drugs(rows)
    return len(rows)


def fetch_label_info(name):
    """يجيب الاستخدامات والتحذيرات من openFDA. يرجع None إذا ما لقى."""
    name = name.replace('"', "").strip()
    params = {"search": f'openfda.generic_name:"{name}"', "limit": 1}
    r = requests.get(OPENFDA_URL, params=params, timeout=TIMEOUT)
    if r.status_code == 404:  # openFDA يرجع 404 إذا ما فيه نتائج
        return None
    r.raise_for_status()
    results = r.json().get("results") or []
    if not results:
        return None
    label = results[0]

    def first(*keys):
        for key in keys:
            value = label.get(key)
            if value:
                return value[0] if isinstance(value, list) else value
        return None

    uses = first("indications_and_usage")
    warnings = first("boxed_warning", "warnings", "warnings_and_cautions")
    if not uses and not warnings:
        return None
    return {"uses": uses, "warnings": warnings}


def get_drug_info(name, refresh=False):
    """معلومات الدواء من الكتالوج. أول مرة تنجلب من openFDA وبعدها تنقرأ من القاعدة.
    يرجع None إذا الدواء مو بالكتالوج أو ما لقينا له معلومات."""
    drug = db.get_drug_by_name(name)
    if drug is None:
        return None
    if drug["info_fetched_at"] and not refresh:
        if drug["info_source"] == "not_found":
            return None
        return {"name": drug["name"], "uses": drug["uses"],
                "warnings": drug["warnings"], "source": drug["info_source"]}

    info = fetch_label_info(drug["name"])
    if info is None:
        db.save_drug_info(drug["id"], None, None, "not_found")
        return None
    db.save_drug_info(drug["id"], info["uses"], info["warnings"], "openFDA")
    return {"name": drug["name"], **info, "source": "openFDA"}


if __name__ == "__main__":
    db.init_db()
    print("جاري تحميل الكتالوج من RxNorm...")
    n = sync_catalog()
    print(f"تم. عدد الأدوية بالقاعدة الآن: {db.count_drugs()} (وصل {n})")
