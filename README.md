<div align="center">

<img src="frontend/public/icon.svg" width="72" alt="Healix">

# Healix

**كل دواء بوقته**

منصة عربية وإنجليزية تذكّر المريض بأدويته، وتشرحها له بلغة بسيطة، وترن بالبيت عن طريق جهاز صغير.

**[🌐 افتح الموقع: helix-peach.vercel.app](https://helix-peach.vercel.app)**

[![الصفحة الرئيسية](docs/images/home.png)](https://helix-peach.vercel.app)

</div>

<div dir="rtl">

## الفكرة

كثير من المرضى، وخصوصًا كبار السن، ينسون موعد الدواء أو يأخذون الجرعة مرتين أو لا يعرفون لماذا وُصف لهم. يجمع Healix الحل في مكان واحد:

1. **يضيف المريض أدويته** كما كتبها الطبيب: الاسم والجرعة والأوقات.
2. **يصله التذكير في الموعد** إشعارًا على هاتفه أو بالبريد أو واتساب، أو برنين جهاز منزلي فيه شاشة.
3. **يؤكد الجرعة بضغطة**، فيُسجَّل أخذها وتنقص الكمية المتبقية.
4. **يتابع الطبيب التزامه** إذا وافق المريض، ويستطيع المريض إلغاء الموافقة في أي وقت.

## المزايا

| الميزة | ماذا تقدم |
|---|---|
| مواعيد مرنة | عدة مرات يوميًا، أو أيام محددة من الأسبوع، أو كل عدة أيام |
| تذكيرات متعددة | إشعار على الهاتف أو الحاسوب حتى والموقع مغلق، والبريد، وواتساب (الواجهة الرسمية فقط)، وزر يرسل رسالة تجريبية فورًا |
| جهاز منزلي | لوحة ESP32 مع شاشة وبازر وزر، وترن للجرعات القريبة حتى لو انقطع الإنترنت |
| مساعد ذكي | يشرح الدواء وفائدته وتحذيراته بالعربية أو الإنجليزية باستخدام Gemini |
| متابعة المخزون | تنبيه قبل أن تنتهي العلبة |
| السجل والالتزام | كل جرعة أُخذت أو فاتت، مع نسبة الالتزام |
| بوابة الطبيب | قراءة فقط، وبموافقة المريض |

## صور من الموقع

</div>

| جرعات اليوم | الأدوية |
|---|---|
| ![جرعات اليوم](docs/images/today.png) | ![الأدوية](docs/images/medicines.png) |

<div dir="rtl">

## كيف يعمل

</div>

```mermaid
flowchart LR
    Web["Website (React)"] --> API["API (FastAPI)"]
    Device["Home device (ESP32)"] --> API
    API --> DB[("PostgreSQL")]
    Worker["Worker"] --> DB
    API --> AI["Gemini"]
    Worker --> AI
    Worker --> Msg["Phone notifications / Email / WhatsApp"]
```

<div dir="rtl">

- **الموقع** يعرض الأدوية والجرعات ويتكلم مع الـ API.
- **الـ API** يتحقق من المستخدم ويحفظ البيانات. كل مستخدم يرى بياناته فقط.
- **الـ worker** عملية منفصلة تخطط الجرعات وترسل التذكيرات، حتى لو كان الموقع مغلقًا.
- **الجهاز المنزلي** يسأل الـ API كل 10 ثوانٍ بمفتاح خاص به، ويرن عند الموعد.

## التقنيات

| الجزء | المستخدم |
|---|---|
| الواجهة | React، TypeScript، Vite، Tailwind |
| الخادم | Python، FastAPI، SQLAlchemy، Alembic |
| قاعدة البيانات | PostgreSQL 16 |
| الذكاء الاصطناعي | Gemini، مع بيانات RxNorm وopenFDA |
| الجهاز | ESP32-S3، شاشة LCD 16x2، بازر |
| الاختبارات | pytest، Playwright، Locust |

## التشغيل السريع

تحتاج Python 3.12 أو أحدث، وNode.js 20.19 أو أحدث، وDocker Desktop.

</div>

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env      # then set JWT_SECRET and GEMINI_API_KEY
docker compose up -d --wait
.venv\Scripts\alembic upgrade head
.venv\Scripts\python catalog.py
npm --prefix frontend install
```

<div dir="rtl">

ثم شغّل كل أمر في نافذة، وافتح http://localhost:3000

</div>

```powershell
.venv\Scripts\uvicorn api:app --port 8000
.venv\Scripts\python worker.py
npm --prefix frontend run dev
```

<div dir="rtl">

## المزيد

- [التشغيل والإعداد الكامل](docs/ENVIRONMENT_SETUP.md): ‏Gemini وواتساب والاختبارات والنشر وشرح الملفات
- [النشر على Railway وVercel](docs/DEPLOYMENT.md)
- [الواجهة البرمجية](docs/API_DOCUMENTATION.md): كل العناوين والصلاحيات
- [الأمان](SECURITY.md): الحماية ونتائج الفحص وما بقي
- [الجهاز المنزلي](hardware/README.md): القطع والتوصيل ورفع الكود
- [نتائج اختبار الضغط](loadtest/README.md)

## حالة المشروع

- الموقع والخادم منشوران ويعملان محليًا أيضًا، وتغطيهما 129 اختبارًا للخادم و20 اختبارًا في متصفح حقيقي.
- كود الجهاز المنزلي مكتوب ولم يُجرَّب بعد على لوحة حقيقية.
- إشعارات الهاتف والبريد تصل إلى أي مستخدم يفعّلها، بدون حساب إضافي. على الآيفون يجب أولًا إضافة الموقع إلى الشاشة الرئيسية.
- واتساب جاهز في الكود، ويحتاج رقم أعمال رسميًا وقوالب توافق عليها Meta ليصل إلى كل المستخدمين، مباشرة من Meta أو عن طريق ElevenLabs. وللتجربة يعمل بمفتاح مجاني من 360dialog يرسل إلى رقم واحد.

## تنبيه طبي

Healix أداة تذكير ومعلومات عامة، وليس جهازًا طبيًا ولا بديلًا عن الطبيب أو الصيدلي. لا يحدد الجرعات ولا يشخّص ولا ينصح بإيقاف علاج. لا تعتمد عليه وحده للأدوية الحرجة.

</div>

---

**In English:** Healix is a bilingual (Arabic and English) medicine reminder. Patients add their prescriptions, get reminders as phone notifications, by email, on WhatsApp or from an ESP32 home alarm, and confirm each dose with one tap. An AI assistant explains each medicine in plain words, and doctors can follow adherence with the patient's consent. It is not a medical device.
