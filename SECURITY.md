# Security

## Reporting a problem

Use **Security > Report a vulnerability** on the GitHub page if it is available. Otherwise open an issue that only asks for a private contact. Do not put details, keys or patient data in a public issue.

## What protects the data

| Risk | Protection |
|---|---|
| Stolen passwords | Argon2id hashes. A login takes the same work whether or not the email exists |
| Brute force | Limits per account and per address, kept in PostgreSQL so they hold across processes |
| Stolen sessions | 15 minute access tokens. The refresh token is an HttpOnly, SameSite=Strict cookie, replaced on each use; a replayed one ends the whole session family. A password change ends the others |
| Reading someone else's data (IDOR) | Every query carries the signed-in user's id. Composite foreign keys make the database itself refuse rows that mix two users |
| CSRF | Data endpoints need a Bearer header. The two cookie endpoints also check the origin |
| SQL injection | SQLAlchemy with bound parameters only |
| XSS | React escaping and a Content-Security-Policy without inline scripts. Email text is escaped |
| Foreign websites (CORS) | Only the listed origins. `*` is refused in production |
| Hidden API address | With `PROXY_SECRET`, only requests that came through the website are answered |
| Large or odd input | 256 KB limit, strict schemas, unknown fields refused. There are no file uploads |
| Secrets in answers or logs | Errors never repeat submitted values. Logs hold no names, emails, health data or message text |
| Forged WhatsApp events | HMAC signature check, and optionally the business account id |
| Notifications on phones | Encrypted for the one browser that asked (RFC 8291), so the company that delivers them cannot read them. The server posts only to the real services of Google, Apple, Mozilla and Microsoft. Signing out, a password change and account deletion end them. The medicine name does show on the screen of the device |
| Home devices | Own key per device, stored as a hash, limited to that person's doses, revocable |
| AI | The key stays on the server. The health profile is sent only with consent. Fixed emergency answers, and an answer with a dose amount the patient never entered is replaced |

Production refuses to start with unsafe settings: a short `JWT_SECRET`, an http address, `*` as an origin, or email written to files.

## Audit of 2026-12-28

| Check | Result |
|---|---|
| Python packages (`pip-audit`) | No known vulnerabilities |
| Website packages (`npm audit`) | No known vulnerabilities |
| Python code (`bandit`) | Nothing high. One medium: the container listens on all interfaces, which hosting requires. Three low, reviewed: the word `bearer`, random retry delays, and starting the server process |
| Key patterns in the whole Git history (Google, Meta, Brevo, GitHub, Telegram, private keys) | None found |
| `.env`, database, dump, key and log files in the Git history | None. Only the `.env.example` templates |

Changed in this round:

- WhatsApp events that belong to another business account are ignored when `WHATSAPP_BUSINESS_ACCOUNT_ID` is set.
- `python whatsapp.py` checks the WhatsApp setup without sending a message or printing a secret.
- Schedules of one medicine that clash at the same time (a daily one with any other, or two weekly ones that share a day) are refused when it is saved.

These checks lower the risk. They do not prove that the application is completely secure, and it has not had an independent penetration test.

## If a secret is exposed

Deleting it from a file or from the latest commit is not enough. Replace it at its source, then update the hosting settings.

| Secret | How to replace it | Effect |
|---|---|---|
| `JWT_SECRET` | New random value in the API and the worker | Everyone signs in again, and each browser gets notifications again after its next visit. With `gmail_script`, also update `KEY_HASH` |
| `PROXY_SECRET` | New random value in the API, the worker and Vercel together, then redeploy all three | The site is down until all three match |
| `GEMINI_API_KEY`, `BREVO_API_KEY`, `MAILJET_*` | Create a new key at the provider, delete the old one | |
| `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_APP_SECRET` | Meta Business settings and App settings | |
| `ELEVENLABS_API_KEY` | ElevenLabs, API Keys: create a new key with the same permissions, then delete the old one | The old key stops at once |
| `D360_SANDBOX_KEY` | Send `NEW KEY` to the 360dialog test chat from the same phone, then update the setting | The old key stops at once |
| Database password | At the database provider | |
| Device key | Remove the device on the website and add it again | |

## Before real patients

- Turn on database backups and try restoring one.
- Use a paid Gemini key: Google may use data sent with free keys to improve its products.
- Use a business email service. `gmail_script` leaves a copy of every message, with medicine names, in the owner's mailbox.
- Check the health data rules of your country, and get an independent security review.
