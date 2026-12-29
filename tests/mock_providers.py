"""Local stand-ins for Gemini, WhatsApp, openFDA and the browsers' notification services. Used by tests/stack.py only; nothing leaves this machine.

GET /_calls shows what was received. MOCK_AI_MS and MOCK_WA_MS set the pretend response time.
"""

import asyncio
import hashlib
import hmac
import json
import os
import time
from collections import deque

import httpx
from fastapi import BackgroundTasks, FastAPI, Request

AI_SECONDS = int(os.environ.get("MOCK_AI_MS", "300")) / 1000
WA_SECONDS = int(os.environ.get("MOCK_WA_MS", "100")) / 1000
APP_SECRET = os.environ.get("WHATSAPP_APP_SECRET", "")
WEBHOOK = os.environ.get("MOCK_WEBHOOK_URL", "")
app = FastAPI()
calls = {"gemini": 0, "whatsapp": 0}
messages = deque(maxlen=200)
pushes = deque(maxlen=200)
http = httpx.AsyncClient(timeout=20)


@app.get("/_calls")
def seen():
    return {**calls, "messages": list(messages), "pushes": list(pushes)}


@app.post("/fcm/send/{browser}", status_code=201)
async def push(browser: str, request: Request):
    pushes.append({"browser": browser, "ttl": request.headers.get("ttl"), "bytes": len(await request.body())})


@app.get("/drug/label.json")
def no_label():
    from fastapi.responses import JSONResponse
    return JSONResponse({"error": {"code": "NOT_FOUND"}}, 404)


@app.post("/{version}/models/{call}")
async def gemini(version: str, call: str, request: Request):
    calls["gemini"] += 1
    schema = json.dumps((await request.json()).get("generationConfig", {}))
    await asyncio.sleep(AI_SECONDS)
    if '"severity"' in schema:
        out = {"usage": "Test usage text.", "benefits": "Test benefit text.", "warnings": ["Test warning."],
               "advice": "Take it as prescribed and ask your pharmacist if unsure.", "severity": "info"}
    else:
        out = {"answer": "This is a test answer. Follow your prescription and ask your pharmacist.", "topic": "purpose",
               "interaction_risk": "none", "based_on": "general_knowledge", "ask_professional": True}
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": json.dumps(out)}]}, "finishReason": "STOP"}],
            "modelVersion": "mock-model", "usageMetadata": {"totalTokenCount": 10}}


async def report(phone_id, wamid, to, callback):
    for status in ("sent", "delivered"):
        item = {"id": wamid, "status": status, "timestamp": str(int(time.time())), "recipient_id": to.lstrip("+")}
        if callback:
            item["biz_opaque_callback_data"] = callback
        raw = json.dumps({"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{
            "field": "messages", "value": {"metadata": {"phone_number_id": phone_id}, "statuses": [item]}}]}]}).encode()
        sign = hmac.new(APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
        try:
            await http.post(WEBHOOK, content=raw, headers={"X-Hub-Signature-256": f"sha256={sign}",
                                                          "Content-Type": "application/json"})
        except httpx.HTTPError:
            pass


@app.post("/{version}/{phone_id}/messages")
async def whatsapp(version: str, phone_id: str, request: Request, background: BackgroundTasks):
    body = await request.json()
    calls["whatsapp"] += 1
    wamid = f"wamid.mock.{calls['whatsapp']}.{time.time_ns()}"
    messages.append(body)
    await asyncio.sleep(WA_SECONDS)
    if WEBHOOK:
        background.add_task(report, phone_id, wamid, body["to"], body.get("biz_opaque_callback_data"))
    return {"messaging_product": "whatsapp", "contacts": [{"input": body["to"]}],
            "messages": [{"id": wamid, "message_status": "accepted"}]}
