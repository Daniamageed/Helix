# التشغيل والإعداد

وصف المشروع في [README](../README.md). كل الأوامر من المجلد الرئيسي للمشروع.

## التشغيل المحلي

المتطلبات: Python 3.12 أو أحدث (مُختبَر على 3.14)، Node.js 20.19 أو أحدث، Docker Desktop. الأوامر لـ PowerShell من مجلد المشروع.

**التجهيز (مرة واحدة)**

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env      # ثم ضع JWT_SECRET و GEMINI_API_KEY
docker compose up -d --wait
.venv\Scripts\alembic upgrade head
.venv\Scripts\python catalog.py  # أسماء الأدوية من RxNorm
npm --prefix frontend install
```

**التشغيل (ثلاث نوافذ)**

```powershell
.venv\Scripts\uvicorn api:app --port 8000
```
```powershell
.venv\Scripts\python worker.py
```
```powershell
npm --prefix frontend run dev
```

افتح http://localhost:3000 وأنشئ حسابًا. في وضع التطوير لا يُرسل البريد فعليًا: افتح http://localhost:3000/test-inbox واضغط رابط التأكيد (الرسائل محفوظة في `dev_outbox/`، ولا توجد هذه الصفحة في نسخة النشر). لإرسال بريد حقيقي ضع `EMAIL_BACKEND=smtp` مع بيانات SMTP.

## نقل البيانات القديمة (medicine.db)

أنشئ حسابًا وأكّد بريده أولًا. الملف القديم يُفتح للقراءة فقط ولا يتغير.

```powershell
.venv\Scripts\python import_sqlite.py --email you@example.com
```
```powershell
.venv\Scripts\python import_sqlite.py --email you@example.com --apply
```

الأمر الأول معاينة فقط. تُطلب موافقة مشاركة الملف الصحي مع الذكاء الاصطناعي من جديد بعد النقل.

## إعداد Gemini

1. أنشئ مفتاحًا من https://aistudio.google.com/apikey وضعه في `GEMINI_API_KEY`. يبقى في الخادم فقط.
2. النموذج هو `GEMINI_MODEL=gemini-3.8-flash` ([الاسم الرسمي](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash)). لا يبدّله الخادم بنموذج آخر عند العطل. إذا أجاب نموذج غيره (تحوّل Google أحيانًا طلبات الإصدارات القديمة) يسجّل الخادم اسمه.
3. بيانات المفاتيح المجانية قد تستخدمها Google لتحسين منتجاتها. استخدم مفتاحًا مدفوعًا مع بيانات مرضى حقيقية.

إذا تعطل Gemini أو تأخر أكثر من 30 ثانية (`GEMINI_TIMEOUT_SECONDS`) يجيب المساعد من المعلومات المحفوظة ويوضح ذلك.

## إشعارات الهاتف والحاسوب

تعمل بدون أي إعداد أو حساب أو كلفة، وتصل حتى والموقع مغلق. يفعّلها المستخدم من الصفحة الأولى أو من صفحة التذكيرات، ثم يتأكد بزر «أرسل رسالة تجريبية».

- تحتاج إلى HTTPS، أو `localhost` أثناء التطوير. فتح الموقع من الهاتف على عنوان مثل `http://192.168.1.5:3000` لا يكفي.
- على الآيفون (iOS 16.4 أو أحدث): زر المشاركة ثم «إضافة إلى الشاشة الرئيسية»، ثم يُفتح Healix من هناك.
- مفتاح الإرسال مشتق من `JWT_SECRET`. إذا غيّرته يعيد كل متصفح الاتصال بنفسه عند الزيارة التالية، ولا تصله إشعارات قبلها.
- النص مشفّر للمتصفح نفسه، فلا تقرؤه الشركة التي توصله. لكن اسم الدواء يظهر على شاشة الجهاز.

## إعداد واتساب (الواجهة الرسمية فقط)

### مباشرة من Meta

1. من https://developers.facebook.com أنشئ تطبيقًا من نوع Business وأضف WhatsApp.
2. ضع في `.env`: ‏`WHATSAPP_PHONE_NUMBER_ID` و`WHATSAPP_BUSINESS_ACCOUNT_ID` و`WHATSAPP_ACCESS_TOKEN` (رمز دائم من System User) و`WHATSAPP_APP_SECRET`.
3. أنشئ القوالب وانتظر الموافقة عليها، بالإنجليزية (`en_US`) والعربية (`ar`):

   | الاسم | النوع | النص |
   |---|---|---|
   | `medication_reminder` | Utility | `It's time to take your {{1}}. Scheduled time: {{2}}. Please follow your prescribed instructions.` |
   | `healix_verification_code` | Authentication | قالب Meta الجاهز مع زر Copy code |

4. اختر قيمة عشوائية لـ `WHATSAPP_VERIFY_TOKEN`، ثم سجّل في Meta العنوان `https://<نطاقك>/api/webhooks/whatsapp` واشترك في `messages`. يحتاج هذا إلى عنوان HTTPS عام؛ بدونه تُرسل الرسائل لكن لا تصل حالة التسليم ولا أوامر الإيقاف.
5. افحص الإعداد. الأمر يقرأ من Meta فقط ولا يرسل أي رسالة، ويوضح ما ينقص (الرقم والقوالب والـ webhook):

   ```powershell
   .venv\Scripts\python whatsapp.py
   ```

6. أعد تشغيل الـ API والـ worker.

لا تُرسل رسالة إلا بعد تأكيد الرقم وموافقة المستخدم. «sent» تعني أن Meta استلمت الرسالة، و«delivered» أنها وصلت. لا يمكن ضمان الوصول في الدقيقة نفسها. وإذا انقطع الاتصال أثناء الإرسال ولم يُعرف مصير الرسالة فلا يُعاد إرسالها، لأن تذكيرًا مكررًا قد يسبب جرعة مضاعفة.

### عن طريق ElevenLabs (بدون حساب مطوّر في Meta)

[ElevenLabs](https://elevenlabs.io/docs/eleven-agents/whatsapp/getting-started) تتصل بواتساب رسميًا وترسل القوالب نفسها إلى كل الأرقام. تبقى شروط Meta كما هي: رقم هاتف غير مستخدم في واتساب، وقوالب موافق عليها، ووسيلة دفع لأن رسائل القوالب مدفوعة.

1. في ElevenLabs افتح **API Keys**، وأعطِ المفتاح صلاحية قسم Agents للقراءة والكتابة (`convai_read` و`convai_write`).
2. أنشئ Agent فارغًا، ومن إعداداته **Privacy > Advanced** شغّل **Zero Retention Mode**. هذه الخطوة ضرورية: بدونها يرد ذكاء اصطناعي على المرضى وتُحفظ أسماء أدويتهم هناك.
3. من **Channels > WhatsApp** اضغط **Import account**، وسجّل الدخول بفيسبوك، ثم أنشئ حساب الأعمال وأكّد الرقم.
4. في [WhatsApp Manager](https://business.facebook.com/latest/whatsapp_manager/) أضف وسيلة الدفع، وأنشئ القالبين المذكورين أعلاه باللغتين.
5. ضع في `.env`: ‏`ELEVENLABS_API_KEY` و`ELEVENLABS_WHATSAPP_PHONE_NUMBER_ID` و`ELEVENLABS_AGENT_ID`. الأمر `python whatsapp.py` يعرض رقم المعرّف وما ينقص، ولا يرسل أي رسالة.
6. أعد تشغيل الـ API والـ worker.

لا تصل حالة التسليم ولا أوامر الإيقاف بالرد، فيوقف المستخدم الرسائل من صفحة التذكيرات. لم يُجرَّب هذا الطريق بعد على حساب حقيقي. إذا كانت إعدادات Meta المباشرة مكتملة فهي التي تُستخدم.

### تجربة واتساب بدون حساب Meta

[360dialog](https://docs.360dialog.com/docs/get-started/sandbox) شريك رسمي لواتساب، ويعطي مفتاح تجربة مجانيًا يرسل رسائل حقيقية:

1. أرسل `START` من واتساب إلى رقم التجربة المكتوب في صفحتهم، فيصلك المفتاح في المحادثة نفسها.
2. ضع المفتاح في `D360_SANDBOX_KEY` داخل `.env`، وأعد تشغيل الـ API والـ worker. الأمر `python whatsapp.py` يتأكد من المفتاح بدون إرسال أي رسالة.
3. من صفحة التذكيرات أضف **الرقم نفسه** الذي طلب المفتاح، وأكّده بالرمز.

حدوده: رقم واحد فقط، و25 رسالة إجمالًا (رموز التحقق محسوبة منها)، ولا تصل حالة التسليم ولا أوامر الإيقاف بالرد. النص العادي في واتساب يصل خلال 24 ساعة من آخر رسالة يرسلها المستخدم، فإذا توقفت الرسائل فأرسل أي رسالة إلى المحادثة. في الموقع المنشور يجب أيضًا وضع الرقم في `D360_SANDBOX_NUMBER` حتى لا يستهلك أحد غيرك الرسائل. وهو للتجربة فقط: لا تستخدمه مع مرضى حقيقيين. ويتوقف استخدامه تلقائيًا عند إكمال أحد الطريقين السابقين.

## إعداد البريد

| `EMAIL_BACKEND` | ما يحتاجه |
|---|---|
| `file` (التطوير فقط) | لا شيء. الرسائل تُكتب في `dev_outbox/` |
| `brevo` (المفضّل للنشر) | `BREVO_API_KEY`، `EMAIL_FROM` |
| `mailjet` | `MAILJET_API_KEY`، `MAILJET_SECRET_KEY`، `EMAIL_FROM` |
| `smtp` | `SMTP_HOST`، `SMTP_PORT`، `SMTP_USER`، `SMTP_PASSWORD` |
| `gmail_script` (للعرض فقط) | `GMAIL_SCRIPT_URL`. الخطوات في [DEPLOYMENT.md](DEPLOYMENT.md) |

`EMAIL_FROM_NAME` هو اسم المرسل (الافتراضي Healix)، وفي `gmail_script` يُكتب الاسم داخل السكربت نفسه. حالة كل رسالة حساب في جدول `email_jobs`، وحالة كل تذكير في `reminders` وتظهر للمستخدم في صفحة التذكيرات. تُعاد رسائل الحسابات 5 مرات بفواصل متزايدة.

كل المتغيرات مشروحة في [.env.example](../.env.example).

## الاختبارات

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```
```powershell
npm --prefix frontend run typecheck
npm --prefix frontend run check:i18n
```
```powershell
Set-Location frontend; npx playwright test; Set-Location ..
```

تعمل الاختبارات على قواعد بيانات مؤقتة ومع خوادم بديلة لـ Gemini وواتساب والإشعارات. لا تُرسل أي رسالة حقيقية. اختبارات Playwright تستخدم متصفح Edge المثبت.

## اختبار الضغط

```powershell
python -m venv .venv-load
.venv-load\Scripts\python -m pip install -r loadtest\requirements.txt
.venv\Scripts\python loadtest\run.py --locust .venv-load\Scripts\locust.exe
```

يستخدم قاعدة منفصلة (`healix_load`) وخوادم بديلة لـ Gemini وواتساب، ويكتب النتائج في `loadtest/results/`. آخر النتائج في [loadtest/README.md](../loadtest/README.md).

## الملفات

| الملف | الوظيفة |
|---|---|
| `api.py`, `auth.py`, `schemas.py` | الواجهة البرمجية، الحسابات والجلسات، التحقق من المدخلات |
| `security.py` | كلمات المرور والرموز وحدود الطلبات |
| `models.py`, `database.py`, `migrations/` | الجداول والاتصال والترحيلات |
| `worker.py`, `planner.py`, `reminders.py` | جدولة الجرعات وطابور التذكيرات |
| `push.py`, `whatsapp.py`, `mailer.py`, `notifier.py` | قنوات الإرسال |
| `ai_service.py`, `chat_service.py`, `catalog.py` | فحص الأدوية والمساعد وبيانات RxNorm وopenFDA |
| `config.py`, `env.py` | الإعدادات |
| `devices.py`, `hardware/` | الجهاز المنزلي: واجهته البرمجية وكود ESP32 |
| `import_sqlite.py` | نقل البيانات القديمة |
| `frontend/` | واجهة React |
| `tests/`, `frontend/e2e/`, `loadtest/` | الاختبارات |

بعد تغيير `models.py`: ‏`alembic revision --autogenerate -m "..."` ثم `alembic upgrade head`.

## قبل النشر للعموم

خطوات Railway وVercel الجاهزة في [DEPLOYMENT.md](DEPLOYMENT.md). لأي استضافة أخرى:

- `APP_ENV=production` و`JWT_SECRET` جديد وكلمة مرور قوية لقاعدة البيانات و`EMAIL_BACKEND=smtp` (أو `brevo` أو `mailjet` أو `gmail_script`).
- HTTPS أمام الواجهة والـ API على النطاق نفسه (`/api`).
- إذا كان هناك reverse proxy فشغّل uvicorn مع `--proxy-headers --forwarded-allow-ips <عنوانه>`، وإلا حُسبت حدود الطلبات على عنوان الـ proxy.
- عملية API واحدة تكفي نحو 100 مستخدم نشط معًا. للمزيد استخدم Linux مع `uvicorn api:app --workers 4` (تجنب `--workers` على Windows، راجع `loadtest/README.md`). يمكن تشغيل أكثر من `worker.py` بأمان.
- نسخ احتياطي مشفر لقاعدة البيانات، ومراقبة `/api/health` (تظهر `worker: false` إذا توقف الـ worker).
