# Healix API

Base path: `/api`. Request and response bodies are JSON unless noted. In development the live schema is at `http://localhost:8000/docs`; it is switched off in production.

## Signing in

| Credential | Lifetime | How it is sent |
|---|---|---|
| Access token (JWT) | 15 minutes | `Authorization: Bearer <token>`. Kept in memory by the website |
| Refresh token | 14 days, replaced on every use | `healix_refresh` cookie: HttpOnly, SameSite=Strict, Secure in production |
| Device key | Until the device is removed | `Authorization: Bearer hx_...`, for `/api/device/*` only |

The account always comes from the credential, never from the request. An id that belongs to someone else is answered exactly like one that does not exist: `404`.

## Errors

`{"detail": "message"}`. For `422` the detail is a list of `{"field", "msg"}` and never repeats the submitted values.

| Code | Meaning |
|---|---|
| 401 | Not signed in, or the session ended |
| 403 | Email not verified, wrong role, or a foreign origin |
| 404 | Not found, or not yours |
| 409 | Conflicts with the current state, for example a dose that is not due yet |
| 413 | Body over 256 KB |
| 422 | Invalid input. Unknown fields are refused |
| 429 | Too many requests. See the `Retry-After` header |
| 503 | Database busy, or WhatsApp is not configured |

## Accounts: `/api/auth`

| Method | Path | Body | Notes |
|---|---|---|---|
| POST | `/register` | `email`, `password` (10 to 128), `full_name`, `role` (`patient` or `clinician`), `language`, `timezone` | Same answer for new and existing emails |
| POST | `/verify-email` | `token` | Works once, for 24 hours |
| POST | `/resend-verification` | | Signed in |
| POST | `/login` | `email`, `password` | Returns `access_token` and `user`, sets the cookie |
| POST | `/refresh` | | Uses the cookie. A replayed token ends the whole session family |
| POST | `/logout` | | |
| POST | `/forgot-password` | `email` | Same answer whether or not the account exists |
| POST | `/reset-password` | `token`, `password` | Works once, for 30 minutes. Ends all sessions |
| GET, PATCH | `/me` | `full_name`, `timezone`, `language` | A new timezone moves future reminders |
| POST | `/change-password` | `current_password`, `new_password` | Ends the other sessions |
| POST | `/delete-account` | `password` | Permanent. Deletes all of the account's data |

Everything below needs a verified email.

## Medicines

| Method | Path | Notes |
|---|---|---|
| GET, POST | `/medicines` | Up to 100 per account |
| GET, PUT, DELETE | `/medicines/{id}` | |
| PUT | `/medicines/{id}/quantity` | `{"quantity": 30}` |
| POST | `/medicines/{id}/take` | Records the latest due dose, or an extra one |
| POST | `/medicines/{id}/review` | Asks for a new AI check |

```json
{
  "name": "Paracetamol", "dose": "500mg", "instructions": "after food", "quantity": 30, "low_threshold": 5,
  "start_date": "2026-12-28", "end_date": null,
  "schedules": [
    {"time": "08:00", "frequency": "daily"},
    {"time": "20:00", "frequency": "weekly", "days_of_week": [0, 3]},
    {"time": "13:00", "frequency": "interval", "interval_days": 2}
  ]
}
```

Days: 0 is Monday, 6 is Sunday. Times are in the account's timezone (`Asia/Baghdad` unless changed). Schedules of one medicine that clash at the same time are refused: a daily one with any other, or two weekly ones that share a day. If two others happen to meet on some day, only one dose is planned.

## Doses and history

| Method | Path | Notes |
|---|---|---|
| GET | `/doses/today`, `/doses/upcoming?days=7&limit=100` | |
| POST | `/doses/{id}/status` | `{"status": "taken"}`, `missed` or `skipped` |
| GET | `/history?limit=50&before=<id>&status=&medicine_id=` | `{"items", "next"}`. Pass `next` as `before` for the next page |
| GET | `/adherence?days=7` | |
| GET | `/alerts` | What the website should show now |
| POST | `/alerts/{id}/taken`, `/snooze` (`{"minutes": 10}`), `/dismiss` | |

## Assistant

| Method | Path | Notes |
|---|---|---|
| POST | `/chat` | `{"message", "medicine_id", "conversation_id"}`. 8 a minute and 100 a day per account |
| GET | `/conversations?limit=&offset=` | |
| GET, DELETE | `/conversations/{id}` | |

The answer carries `reply`, `topic`, `interaction_risk`, `source`, `references`, `model`, `disclaimer` and `conversation_id`. `source` is `ai`, `saved`, `offline` or `safety_rule`, so the caller can tell when the AI did not answer.

## Reminder settings

| Method | Path | Notes |
|---|---|---|
| GET, PATCH | `/notifications/settings` | `email_enabled`, `whatsapp_enabled`, `followup_minutes` (0, 10, 15, 20 or 25). The channels are independent. `push_browsers` is the number of browsers that receive notifications. `whatsapp_replies` is false when a partner carries the messages: replying STOP does not reach Healix then |
| POST | `/notifications/test` | Sends a message now to this person's browsers and, when it is on, their email. Answers `{"push", "email"}`. 6 an hour. 409 when both are off, 502 when no browser took it |
| GET | `/push` | `{"key"}`, the public key a browser needs to subscribe |
| POST | `/push/subscribe` | What the browser returns: `{"endpoint", "keys": {"p256dh", "auth"}}`. The browser then belongs to this person only. The newest 5 are kept. 422 for an address that is not Google, Apple, Mozilla or Microsoft |
| POST | `/push/unsubscribe` | `{"endpoint"}` |
| POST | `/notifications/whatsapp/start` | `{"phone", "consent": true}`. Sends a code. 409 in test mode for any phone but the one that owns the test key, or when its 25 messages are used up |
| POST | `/notifications/whatsapp/verify` | `{"code"}` |
| DELETE | `/notifications/whatsapp` | Withdraws consent and forgets the number |
| GET | `/notifications/log?limit=30&before=<id>` | Delivery state of each reminder |

Reminder states: `queued`, `sending`, `sent` (the provider accepted it), `delivered`, `read`, `failed`, `expired`, `cancelled`, `unknown` (unclear, so it is not sent again).

## Health profile, sharing, medicine names

| Method | Path | Notes |
|---|---|---|
| GET, PUT | `/patient` | Goes to the AI only with `ai_consent: true` |
| GET, POST | `/care-links` | `{"email"}` of a doctor |
| DELETE | `/care-links/{id}` | Ends the access at once |
| GET | `/clinic/patients`, `/clinic/patients/{id}`, `/clinic/patients/{id}/doses` | Role `clinician`, read only, consenting patients only |
| GET | `/drugs/search?q=`, `/drugs/count` | |
| POST | `/catalog/sync` | Role `admin` |

## Home device (ESP32)

| Method | Path | Used by |
|---|---|---|
| GET, POST | `/devices` | The website. The key is shown once |
| DELETE | `/devices/{id}` | The website. The key stops at once |
| GET | `/device/doses` | The device, every 10 seconds. Plain text, next 24 hours |
| POST | `/device/doses/{id}/taken`, `/device/doses/{id}/snooze` | The device button |

```
HEALIX|<server time>|<seconds to add for local time>
<dose id>|<ring at>|<planned HH:MM>|<medicine>|<amount>
```

The device reads the same doses as every other channel, so an answer on the website stops the device and the other way round. A device counts as connected if it was seen in the last 90 seconds.

## Webhook and health

| Method | Path | Notes |
|---|---|---|
| GET | `/webhooks/whatsapp` | Meta's subscription check with `WHATSAPP_VERIFY_TOKEN` |
| POST | `/webhooks/whatsapp` | Refused without a valid `X-Hub-Signature-256` |
| GET | `/health` | `{"ok": true, "worker": true}`. `worker` is false after 60 seconds without a sign of life |
