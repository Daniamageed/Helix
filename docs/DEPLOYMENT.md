# النشر على Railway وVercel

```
الزائر ──► Vercel (الواجهة) ──/api──► Railway: API ──► PostgreSQL ◄── Railway: worker
```

المتصفح يتكلم مع موقع Vercel فقط، وVercel يمرر `/api` إلى Railway. رتّب الخطوات كما هي.

## 1. قبل البدء

- حساب [Railway](https://railway.com) وحساب [Vercel](https://vercel.com)، وكلاهما مربوط بـ GitHub. راجع الأسعار أولًا: الـ worker وقاعدة البيانات يعملان طوال الوقت. وخطة Vercel المجانية للاستخدام الشخصي غير التجاري.
- حساب [Brevo](https://www.brevo.com) لإرسال البريد. أضف بريد المرسل وأكّده من Senders، ثم أنشئ مفتاحًا من SMTP & API > API Keys. السبب أن Railway [يمنع SMTP](https://docs.railway.com/networking/outbound-networking) في الخطط الأقل من Pro، وBrevo يرسل عبر HTTPS. بدون بريد لا يستطيع أحد تأكيد حسابه.
- بديل Brevo هو [Mailjet](https://www.mailjet.com): أكّد بريد المرسل، ثم خذ API Key وSecret Key من API Key Management. في الخطوة 2 ضع `EMAIL_BACKEND=mailjet` و`MAILJET_API_KEY` و`MAILJET_SECRET_KEY` بدل سطري Brevo.
- للتجربة بدون انتظار موافقة شركة بريد: الصق [gmail_sender.gs](../tools/gmail_sender.gs) في مشروع على [script.google.com](https://script.google.com)، وضع في `KEY_HASH` ناتج الأمر `python mailer.py` (شغّله بقيمة `JWT_SECRET` نفسها الموجودة في Railway، وأعده إذا غيّرتها)، ثم **Deploy > New deployment > Web app** (Execute as: Me، Who has access: Anyone). ضع `EMAIL_BACKEND=gmail_script` و`GMAIL_SCRIPT_URL`. الحد [100 مستلم يوميًا](https://developers.google.com/apps-script/guides/services/quotas) لحساب Gmail الشخصي، وتبقى نسخة من كل رسالة في بريدك المرسل، لذلك لا تستخدمه مع مرضى حقيقيين.
- قيمتان عشوائيتان، واحدة لـ `JWT_SECRET` وواحدة لـ `PROXY_SECRET`. شغّل الأمر مرتين:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

لا تستخدم `JWT_SECRET` الموجود في جهازك، ولا تكتب أي مفتاح داخل ملفات المشروع لأن المستودع عام.

## 2. Railway

1. **New Project > Deploy from GitHub repo** واختر المستودع. هذه خدمة الـ API، ويستخدم Railway ملف `Dockerfile` تلقائيًا.
2. في المشروع نفسه: **Create > Database > PostgreSQL**.
3. في خدمة الـ API افتح **Variables > Raw Editor** والصق هذا بعد تعبئته:

```
APP_ENV=production
DATABASE_URL=${{Postgres.DATABASE_URL}}
JWT_SECRET=
PROXY_SECRET=
FRONTEND_URL=https://healix.example
EMAIL_BACKEND=brevo
BREVO_API_KEY=
EMAIL_FROM=
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.8-flash
```

   اترك `FRONTEND_URL` كما هو الآن، وسنغيّره في الخطوة 4.

4. **Settings > Networking > Generate Domain**، وانسخ العنوان.
5. **Settings > Healthcheck Path**: ضع `/api/health`.
6. أنشئ خدمة ثانية من المستودع نفسه (**Create > GitHub Repo**) وسمّها `worker`. ضع لها المتغيرات نفسها، وأضف:

```
SERVICE=worker
```

   لا تنشئ لها عنوانًا ولا Healthcheck.

الجداول تُنشأ وتُحدَّث تلقائيًا عند كل تشغيل (`start.py` ينفّذ `alembic upgrade head` بقفل يمنع التداخل بين الخدمتين)، ولا يُحذف شيء من البيانات. وأسماء الأدوية تُنزَّل أول مرة. الـ API والـ worker لا يحفظان أي ملف، فلا تحتاج إلى Volume إلا لقاعدة البيانات، ويضيفه Railway بنفسه.

Vercel يعيد النشر مع كل رفع إلى `main`. خدمتا Railway قد لا تفعلان ذلك، فأعد نشرهما يدويًا بعد كل تغيير في الخادم.

## 3. Vercel

1. **Add New > Project** واختر المستودع.
2. **Root Directory**: اختر `frontend`.
3. **Environment Variables**:

| الاسم | القيمة |
|---|---|
| `API_URL` | عنوان Railway من الخطوة 2، مثل `https://xxx.up.railway.app` |
| `PROXY_SECRET` | القيمة نفسها الموجودة في Railway |

4. **Deploy**، ثم انسخ عنوان الموقع.

## 4. الربط الأخير

في Railway غيّر `FRONTEND_URL` في **الخدمتين** إلى عنوان Vercel الأساسي (بدون `/` في آخره)، ثم أعد نشرهما. بدون هذه الخطوة يخرج المستخدم من حسابه عند تحديث الصفحة، وتكون روابط البريد خاطئة.

## 5. التأكد

1. افتح `https://<موقعك>/api/health`. يجب أن يظهر `"worker": true`.
2. أنشئ حسابًا وأكّد البريد. إذا لم تصل الرسالة فانظر في Spam، ثم في Logs الخاصة بـ `worker`.
3. من الهاتف: اضغط «أرسل إشعارًا إلى هذا الجهاز» ثم «أرسل رسالة تجريبية». يجب أن يصل الإشعار خلال ثوانٍ (على الآيفون أضف الموقع إلى الشاشة الرئيسية أولًا).
4. أضف دواءً موعده بعد دقيقتين وأغلق الصفحة. يجب أن يصل التذكير في موعده.

| المشكلة | السبب المعتاد |
|---|---|
| `Please use the website address` | `PROXY_SECRET` مختلف بين Vercel وRailway، أو فتحت عنوان Railway مباشرة |
| فشل البناء في Vercel مع `Set API_URL` | المتغير ناقص أو لا يبدأ بـ `https://` |
| يخرج المستخدم عند تحديث الصفحة | `FRONTEND_URL` لا يطابق عنوان الموقع |
| `"worker": false` | خدمة `worker` متوقفة أو ينقصها `SERVICE=worker` |

عناوين Preview التي ينشئها Vercel لكل فرع لا يعمل فيها الدخول كاملًا. استخدم العنوان الأساسي.

## 6. واتساب والجهاز المنزلي

- **واتساب:** أضف متغيراته إلى الخدمتين: خمسة لـ Meta مباشرة، أو ثلاثة لـ ElevenLabs (راجع [ENVIRONMENT_SETUP.md](ENVIRONMENT_SETUP.md)). مع Meta عنوان الـ webhook هو `https://<موقعك>/api/webhooks/whatsapp`.
- **ESP32:** في `config.h` ضع `SERVER` بعنوان موقع Vercel، وضع في `ROOT_CA` شهادة الجذر للموقع.

## قبل استقبال مرضى حقيقيين

- فعّل النسخ الاحتياطي لقاعدة البيانات في Railway وجرّب استعادته.
- استخدم مفتاح Gemini مدفوعًا. قد تستخدم Google بيانات المفاتيح المجانية لتحسين منتجاتها.
- تذكيرات البريد فيها اسم الدواء وتمر عبر خدمة البريد التي تختارها، وبيانات المرضى محفوظة لدى Railway. راجع قوانين بلدك وأخبر المستخدمين في سياسة خصوصية.
