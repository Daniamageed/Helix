"""catalog.py - verified drug data.

  RxNorm (NIH)  -> drug names          python catalog.py   (run once to fill the catalogue)
  openFDA       -> official label text (uses, warnings, interactions), fetched once per drug and cached
"""

import requests
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

import database as db
from config import get_settings
from models import Drug

RXNAV_URL = "https://rxnav.nlm.nih.gov/REST/allconcepts.json"


def upsert_drugs(rows):
    with db.session() as s:
        for i in range(0, len(rows), 2000):
            s.execute(insert(Drug).values([{"rxcui": r, "name": n, "tty": t} for r, n, t in rows[i:i + 2000]])
                      .on_conflict_do_nothing(index_elements=["rxcui"]))


def count_drugs():
    with db.session() as s:
        return s.scalar(select(func.count()).select_from(Drug))


def search_drugs(prefix, limit=10):
    prefix = prefix.strip().lower()
    if not prefix:
        return []
    with db.session() as s:
        rows = s.execute(select(Drug.id, Drug.name).where(func.lower(Drug.name).startswith(prefix, autoescape=True))
                         .order_by(func.lower(Drug.name)).limit(limit)).all()
    return [{"id": i, "name": n} for i, n in rows]


def find_drug_id(s, name):
    return s.scalar(select(Drug.id).where(func.lower(Drug.name) == name.strip().lower()).order_by(Drug.id).limit(1))


def sync_catalog(ttys=("IN",)):
    """Download RxNorm names. IN = active ingredients; add "BN" for brand names."""
    r = requests.get(RXNAV_URL, params={"tty": " ".join(ttys)}, timeout=30)
    r.raise_for_status()
    concepts = r.json().get("minConceptGroup", {}).get("minConcept") or []
    rows = [(str(c["rxcui"]), c["name"], c.get("tty")) for c in concepts if c.get("rxcui") and c.get("name")]
    upsert_drugs(rows)
    return len(rows)


def fetch_label_info(name):
    name = name.replace('"', "").replace("\\", "").strip()
    r = requests.get(get_settings().openfda_url, params={"search": f'openfda.generic_name:"{name}"', "limit": 1}, timeout=15)
    if r.status_code == 404:            # openFDA's way of saying "no results"
        return None
    r.raise_for_status()
    results = r.json().get("results") or []
    if not results:
        return None

    def first(*keys):
        for key in keys:
            value = results[0].get(key)
            if value:
                return (value[0] if isinstance(value, list) else str(value))[:6000]
        return None
    info = {"uses": first("indications_and_usage"),
            "warnings": first("boxed_warning", "warnings", "warnings_and_cautions"),
            "interactions": first("drug_interactions", "ask_doctor_or_pharmacist")}
    return info if any(info.values()) else None


def get_label(drug_id):
    """Cached label for a catalogue drug, or None. Network errors propagate and are not cached."""
    if drug_id is None:
        return None
    with db.session() as s:
        drug = s.get(Drug, drug_id)
    if drug is None:
        return None
    if not drug.info_fetched_at:
        info = fetch_label_info(drug.name) or {}
        with db.session() as s:
            s.execute(update(Drug).where(Drug.id == drug_id).values(
                uses=info.get("uses"), warnings=info.get("warnings"), interactions=info.get("interactions"),
                info_source="openFDA" if info else "not_found", info_fetched_at=func.now()))
        drug.uses, drug.warnings, drug.interactions = (info.get(k) for k in ("uses", "warnings", "interactions"))
        drug.info_source = "openFDA" if info else "not_found"
    if drug.info_source != "openFDA":
        return None
    return {"name": drug.name, "uses": drug.uses, "warnings": drug.warnings, "interactions": drug.interactions,
            "source": "openFDA"}


if __name__ == "__main__":
    print("Downloading drug names from RxNorm...")
    print(f"Received {sync_catalog()}, catalogue now holds {count_drugs()} drugs")
