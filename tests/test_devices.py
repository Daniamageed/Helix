"""The home device: its key, what it can read, and answering a dose from the button."""

import pytest
from conftest import MED
from sqlalchemy import text

import database as db


@pytest.fixture
def device(client):
    def connect(person):
        key = person("POST", "/devices", {"name": "Kitchen"}, 201)["key"]

        def call(method, path, expect=200):
            r = client.request(method, "/api/device" + path, headers={"Authorization": f"Bearer {key}"})
            assert r.status_code == expect, r.text
            return r.text
        call.key = key
        return call
    return connect


def rows(answer):
    head, *lines = answer.splitlines()
    return head.split("|"), [x.split("|") for x in lines]


def ring_now(minutes=1):
    with db.session() as s:
        return s.execute(text("UPDATE dose_events SET due_at = now() - make_interval(mins => :m) WHERE id = "
                              "(SELECT id FROM dose_events WHERE status = 'pending' ORDER BY due_at LIMIT 1) "
                              "RETURNING id"), {"m": minutes}).scalar()


def test_ring_take_and_snooze(signup, device):
    u = signup()
    m = u("POST", "/medicines", {**MED, "name": "Metformin", "dose": "1 tablet", "quantity": 9}, 201)
    d, e = device(u), ring_now()
    head, doses = rows(d("GET", "/doses"))
    assert head[0] == "HEALIX" and abs(int(head[1]) - db.utcnow().timestamp()) < 5 and head[2] == "10800"
    assert doses[0][0] == str(e) and int(doses[0][1]) <= int(head[1]) and doses[0][3:] == ["Metformin", "1 tablet"]
    d("POST", f"/doses/{e}/snooze")
    again = next(x for x in rows(d("GET", "/doses"))[1] if x[0] == str(e))
    assert 590 <= int(again[1]) - int(head[1]) <= 605 and again[2] == doses[0][2]      # rings later, planned time stays
    assert u("GET", "/alerts") == []                                                     # the website agrees
    d("POST", f"/doses/{e}/taken")
    d("POST", f"/doses/{e}/taken")                                                       # a retry changes nothing
    assert u("GET", f"/medicines/{m['id']}")["quantity"] == 8
    assert str(e) not in [x[0] for x in rows(d("GET", "/doses"))[1]]
    assert u("GET", "/devices")[0]["online"] is True


def test_old_doses_do_not_ring(signup, device):
    u = signup()
    u("POST", "/medicines", MED, 201)
    d, e = device(u), ring_now(31)
    assert str(e) not in [x[0] for x in rows(d("GET", "/doses"))[1]]


@pytest.mark.parametrize("name, dose, shown", [
    ("باراسيتامول", "حبة واحدة", ["Medicine: see app", "dose: see app"]),
    ("Vitamin D | 5\nx", "100 µg", ["Vitamin D / 5 x", "dose: see app"]),
    ("Zinc", "1 tablet of 100 mg in the morning", ["Zinc", "dose: see app"]),          # too long: never cut an amount
])
def test_screen_text_is_whole_or_replaced(signup, device, name, dose, shown):
    u = signup()
    u("POST", "/medicines", {**MED, "name": name, "dose": dose}, 201)
    d = device(u)
    ring_now()
    assert rows(d("GET", "/doses"))[1][0][3:] == shown


def test_key_reaches_only_its_owner_and_stops_when_removed(signup, device, client):
    a, b = signup("a@example.com"), signup("b@example.com")
    b("POST", "/medicines", {**MED, "name": "SecretMed"}, 201)
    d, e = device(a), ring_now()
    assert "SecretMed" not in d("GET", "/doses")
    d("POST", f"/doses/{e}/taken", 404)
    d("POST", f"/doses/{e}/snooze", 404)
    mine = a("GET", "/devices")[0]["id"]
    b("DELETE", f"/devices/{mine}", expect=404)
    assert b("GET", "/devices") == [] and "key" not in str(a("GET", "/devices"))
    device_headers = {"Authorization": f"Bearer {d.key}"}
    assert client.get("/api/medicines", headers=device_headers).status_code == 401      # not an account session
    assert client.get("/api/device/doses", headers=a.headers).status_code == 401        # and the other way round
    assert client.get("/api/device/doses").status_code == 401
    with db.session() as s:
        assert d.key not in str(s.execute(text("SELECT * FROM devices")).all())
    a("DELETE", f"/devices/{mine}")
    d("GET", "/doses", 401)


def test_limit(signup):
    u = signup()
    for _ in range(5):
        u("POST", "/devices", {"name": "x"}, 201)
    u("POST", "/devices", {"name": "x"}, 409)
