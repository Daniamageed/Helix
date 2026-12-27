"""Load test:   python loadtest/run.py --locust path/to/locust [--users 50 100 200] [--seconds 60]

Uses its own database (healix_load) and MOCK Gemini and WhatsApp servers, so AI and message times are simulated.
While people use the site, reminders fall due and the worker sends them. Then a burst fills the queue at once.
Results go to loadtest/results/.
"""

import argparse
import csv
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import psycopg
from argon2 import PasswordHasher

ROOT = Path(__file__).parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import stack  # noqa: E402

PORT, ACCOUNTS, NAME = 8020, 250, "load"
OUT = ROOT / "loadtest" / "results"


def connect():
    return psycopg.connect(f"{stack.ADMIN_URL.rsplit('/', 1)[0]}/healix_{NAME}", autocommit=True)


def seed(c):
    password = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1).hash("load test password")
    c.execute("""INSERT INTO users (email, password_hash, email_verified_at)
                 SELECT 'load' || n || '@example.com', %s, now() FROM generate_series(1, %s) n""", (password, ACCOUNTS))
    c.execute("""INSERT INTO notification_preferences (user_id, whatsapp_number, whatsapp_verified_at,
                   whatsapp_consent_at, whatsapp_enabled) SELECT id, '+96477' || lpad(id::text, 8, '0'), now(), now(), true FROM users""")
    c.execute("""INSERT INTO medicines (user_id, name, dose, quantity, start_date, review_status, planned_until)
                 SELECT id, 'Seed medicine ' || n, '1 tablet', 500, current_date - 90, 'done', now() + interval '30 days'
                 FROM users, generate_series(1, 4) n""")
    c.execute("""INSERT INTO schedules (user_id, medicine_id, time_of_day)
                 SELECT user_id, id, t FROM medicines, unnest(ARRAY['08:00', '20:00']::time[]) t""")
    c.execute("""INSERT INTO dose_events (user_id, medicine_id, due_at, status, responded_at, enqueued_at)
                 SELECT m.user_id, m.id, d + s.time_of_day, CASE WHEN random() < .85 THEN 'taken' ELSE 'missed' END,
                        d + s.time_of_day, d + s.time_of_day
                 FROM medicines m JOIN schedules s ON s.medicine_id = m.id,
                      generate_series(current_date - 90, current_date - 1, interval '1 day') d""")
    c.execute("ANALYZE")
    return c.execute("SELECT count(*) FROM dose_events").fetchone()[0]


def due(c, seconds):
    """One dose per account, due in `seconds`."""
    return c.execute("""INSERT INTO dose_events (user_id, medicine_id, due_at)
                        SELECT user_id, min(id), now() + make_interval(secs => %s) FROM medicines
                        WHERE name LIKE 'Seed%%' GROUP BY user_id ON CONFLICT DO NOTHING""", (seconds,)).rowcount


class Sampler(threading.Thread):
    def __init__(self, procs):
        super().__init__(daemon=True)
        self.groups = {}
        for label, p in zip(("mock", "api", "worker"), procs):
            root = psutil.Process(p.pid)
            self.groups[label] = [root, *root.children(recursive=True)]
        for p in sum(self.groups.values(), []):
            p.cpu_percent()
        self.rows, self.on = [], True

    def run(self):
        with connect() as c:
            while self.on:
                time.sleep(2)
                row = {}
                for label, ps in self.groups.items():
                    row[f"{label}_cpu"] = sum(p.cpu_percent() for p in ps)
                    row[f"{label}_mb"] = sum(p.memory_info().rss for p in ps) / 1e6
                active, total = c.execute("""SELECT count(*) FILTER (WHERE state = 'active'), count(*)
                    FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()""").fetchone()
                row.update(db_active=active, db_connections=total, machine_cpu=psutil.cpu_percent())
                self.rows.append(row)

    def summary(self):
        self.on = False
        self.join()
        return {k: {"avg": round(sum(r[k] for r in self.rows) / len(self.rows), 1), "max": round(max(r[k] for r in self.rows), 1)}
                for k in self.rows[0]}


def db_stats(c):
    keys = ("xact_commit", "xact_rollback", "deadlocks", "blks_hit", "blks_read")
    return dict(zip(keys, c.execute(f"SELECT {', '.join(keys)} FROM pg_stat_database WHERE datname = current_database()").fetchone()))


def reminders(c, since):
    """Lag = message accepted by the (mock) provider, minus the time the dose was due."""
    r = c.execute("""SELECT count(*), count(*) FILTER (WHERE r.status = 'delivered'), count(DISTINCT dose_event_id),
          round(percentile_cont(.5) WITHIN GROUP (ORDER BY extract(epoch FROM r.sent_at - e.due_at))::numeric, 2),
          round(percentile_cont(.95) WITHIN GROUP (ORDER BY extract(epoch FROM r.sent_at - e.due_at))::numeric, 2),
          round(max(extract(epoch FROM r.sent_at - e.due_at))::numeric, 2),
          extract(epoch FROM max(r.sent_at) - min(r.created_at))
        FROM reminders r JOIN dose_events e ON e.id = r.dose_event_id WHERE r.created_at >= %s""", (since,)).fetchone()
    return dict(zip(("messages", "delivered", "doses", "lag_p50_s", "lag_p95_s", "lag_max_s", "span_s"),
                    [float(x) if x is not None else None for x in r]))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--locust", default="locust")
    a.add_argument("--users", type=int, nargs="+", default=[50, 100, 200])
    a.add_argument("--seconds", type=int, default=60)
    a.add_argument("--api-workers", type=int, default=4)
    a.add_argument("--burst", type=int, default=2000)
    args = a.parse_args()
    OUT.mkdir(exist_ok=True)
    procs = stack.start(NAME, PORT, 3020, api_workers=args.api_workers, MOCK_AI_MS="1500", MOCK_WA_MS="200",
                        AI_REQUESTS_PER_DAY="100000")
    report = {"api_workers": args.api_workers, "seconds": args.seconds, "runs": []}
    try:
        with connect() as c:
            report["dose_rows"] = seed(c)
            for users in args.users:
                since = c.execute("SELECT now()").fetchone()[0]
                due(c, 20), due(c, 35)
                before, sampler = db_stats(c), Sampler(procs)
                sampler.start()
                prefix = OUT / f"{users}"
                subprocess.run([args.locust, "-f", str(ROOT / "loadtest" / "locustfile.py"), "--headless", "--only-summary",
                                "-u", str(users), "-r", str(max(10, users // 5)), "-t", f"{args.seconds}s", "--host",
                                f"http://127.0.0.1:{PORT}", "--csv", str(prefix), "--loglevel", "WARNING"], stdout=subprocess.DEVNULL)
                usage = sampler.summary()
                time.sleep(3)
                after = db_stats(c)
                with open(f"{prefix}_stats.csv", newline="") as f:
                    rows = [{k: r[k] for k in ("Name", "Request Count", "Failure Count", "Average Response Time", "50%", "95%", "99%", "Requests/s")}
                            for r in csv.DictReader(f)]
                report["runs"].append({"users": users, "requests": rows, "usage": usage, "reminders": reminders(c, since),
                                       "db": {k: after[k] - before[k] for k in after}})
                print(users, "users:", rows[-1], report["runs"][-1]["reminders"], flush=True)
            if args.burst:
                since = c.execute("SELECT now()").fetchone()[0]
                for i in range(args.burst // ACCOUNTS):
                    due(c, 2 + i / 1000)
                time.sleep(4)
                while c.execute("SELECT count(*) FROM reminders WHERE status IN ('queued','sending')").fetchone()[0]:
                    time.sleep(0.5)
                time.sleep(3)
                report["burst"] = reminders(c, since)
                print("burst:", report["burst"], flush=True)
    finally:
        stack.stop(procs)
        (OUT / "report.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
