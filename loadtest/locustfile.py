"""What one signed-in patient does. Start it with loadtest/run.py, which prepares the accounts."""

import itertools
import random
import uuid

from locust import FastHttpUser, between, task

PASSWORD = "load test password"
numbers = itertools.count(1)


class Patient(FastHttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        self.headers = {}
        n = next(numbers)
        r = self.client.post("/api/auth/login", json={"email": f"load{n}@example.com", "password": PASSWORD})
        self.headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    def call(self, method, path, name=None, **kw):
        return self.client.request(method, "/api" + path, headers=self.headers, name=f"{method} {name or path}", **kw)

    @task(10)
    def dashboard(self):
        for path in ("/doses/today", "/doses/upcoming", "/adherence?days=7", "/medicines", "/alerts"):
            self.call("GET", path)

    @task(6)
    def alerts(self):
        self.call("GET", "/alerts")

    @task(3)
    def history(self):
        self.call("GET", "/history?limit=50")

    @task(3)
    def medicine_crud(self):
        body = {"name": "Load medicine", "dose": "1 tablet", "times": ["07:00", "15:00", "23:00"], "quantity": 60}
        r = self.call("POST", "/medicines", json=body)
        if r.status_code != 201:
            return
        path = f"/medicines/{r.json()['id']}"
        self.call("GET", path, "/medicines/{id}")
        self.call("PUT", path, "/medicines/{id} (new schedule)", json={**body, "times": ["08:00", "20:00"]})
        self.call("POST", path + "/take", "/medicines/{id}/take")
        self.call("DELETE", path, "/medicines/{id}")

    @task(1)
    def assistant(self):
        self.call("POST", "/chat", json={"message": "What is this medicine for?"})

    @task(1)
    def register(self):
        self.client.post("/api/auth/register", name="POST /auth/register", json={
            "email": f"new{uuid.uuid4().hex}@example.com", "password": PASSWORD, "full_name": random.choice("ABC")})
