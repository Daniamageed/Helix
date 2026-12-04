import { httpApi } from './httpApi'
import { localApi } from './localApi'

// بدون backend (الوضع الحالي): البيانات تنخزن بالمتصفح فقط.
// لما يجهز الـ backend: حطي VITE_USE_BACKEND=true بملف .env وشغّلي FastAPI.
export const backendMode = import.meta.env.VITE_USE_BACKEND === 'true'

export const api = backendMode ? httpApi : localApi
