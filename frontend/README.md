# واجهة Healix

React وTypeScript وVite وTailwind. طريقة التشغيل في [دليل التشغيل](../docs/ENVIRONMENT_SETUP.md).

- **النصوص:** تُكتب بالإنجليزية داخل `t('...')` وترجمتها في `src/ar.ts`. الأمر `npm run check:i18n` يفشل إذا نقصت ترجمة.
- **الجلسة:** رمز الدخول في الذاكرة فقط، ورمز التجديد في HttpOnly cookie لا تراه الصفحة (`src/api.ts`).
- **الألوان والأنماط:** `tailwind.config.js` و`src/index.css`.
- **الأوقات:** تُعرض بتوقيت الحساب وليس بتوقيت الجهاز (`src/lib/time.ts`).
- **عنوان خادم آخر:** ‏`$env:API_URL="http://127.0.0.1:8001"; npm run dev`.
- **صورة الصفحة الرئيسية:** ‏`public/morning-reminder.jpg`.
