# Healix — واجهة تذكير الأدوية (React + TypeScript + Vite + Tailwind)

الواجهة **مربوطة بالـ backend** (ملف `.env` فيه `VITE_USE_BACKEND=true`).
إذا تريدين تجربين التصميم بدون سيرفر، غيّريه إلى `false`: البيانات تنخزن وقتها بالمتصفح فقط.

## التشغيل
```
npm install
npm run dev        # http://localhost:3000
```

## الصفحات (routing)
| المسار | الصفحة |
|---|---|
| `/` | الـ landing (تصميم Healix تبعج بالسما المتحركة) |
| `/patient` | **لوحة المريض**: جرعات اليوم، الجرعة القادمة، الالتزام، الأدوية القريبة من النفاد |
| `/patient/medicines` | إضافة الأدوية وإدارتها |
| `/patient/history` | سجل الجرعات المأخوذة |
| `/patient/profile` | معلومات المريض + موافقة مشاركتها مع الـ AI |
| `/doctor` | **لوحة الطبيب والممرض**: معلومات المريض، نسبة الالتزام، الجرعات الفائتة، حسب الدواء |
| `/doctor/doses` | سجل كل الجرعات (مأخوذة / فائتة / بالانتظار) |

"Get Started" بالـ landing يفتح `/doctor` بتبويب الأطباء و`/patient` بتبويب المرضى. نافذة التنبيه (`AlertCenter`) تظهر فوق أي صفحة.

## الألوان
- **الـ landing**: تصميم Healix تبعج (صورة المستشفى `public/hospital-clean.jpg` + قناع السما `public/sky-mask.png`). إعدادات الحركة بأول `src/pages/Landing.tsx` (الكائن `SKY`) والـ CSS بـ `src/pages/Landing.css`.
- **لوحات التحكم** (`/patient` و`/doctor`): ألوان الـ palette (أزرق داكن)، معرّفة بـ `tailwind.config.js` تحت `navy`:
  `900 #111522` الخلفية، `800 #1E263B` الكروت والقائمة، `700 #303D59` العناصر الثانوية، `600 #536684` الحدود والعنصر الفعال،
  `400 #98A9C4` النص الثانوي، `100 #DCE3EF` النص الأساسي والأزرار.
  أنماط الكروت والأزرار والحقول المشتركة بـ `src/components/ui.tsx`، والخلفية بـ `src/components/AppBackground.tsx`.

## نصوص الـ landing
بأول `Landing.tsx` (الثابت `CONTENT`): عنوان وفقرة ووجهة كل زر لكل تبويب.

## الاتصال بالـ backend
- الطلبات تروح لـ `/api` وVite يحولها إلى `http://127.0.0.1:8000` (انظري `vite.config.ts`).
- لازم الـ backend يكون شغال (`uvicorn api:app --port 8000` من المجلد الرئيسي).
- كل الاتصال بملف واحد: `src/httpApi.ts`، والوضع بدون سيرفر بـ `src/localApi.ts`. غيّري `.env` وأعيدي `npm run dev`.

## هيكل الملفات
```
src/
  main.tsx, App.tsx          نقطة البداية والـ routes
  api.ts                     يختار localApi أو httpApi
  localApi.ts, httpApi.ts    مصدر البيانات
  types.ts
  components/                DashboardLayout, Logo, AppBackground, AlertCenter, SeverityChip, PageShell, ui, ...
  hooks/useAdherence.ts      يجيب بيانات الالتزام ويحدّثها
  lib/schedule.ts            يبني جدول جرعات اليوم
  pages/                     Landing, PatientOverview, Medicines, History, PatientProfile, DoctorOverview, DoctorDoses
```
