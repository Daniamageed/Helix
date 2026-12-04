"""web_device.py - جهاز "ويب": التنبيهات تنخزن بالذاكرة والواجهة (React) تسحبها

نفس واجهة Device اللي يستخدمها الـ scheduler. لاحقاً الهاردوير (Raspberry Pi)
يكدر يسحب نفس التنبيهات من الـ API أو يطبق Device خاص بيه.
"""

import itertools
import threading
from datetime import datetime

from device import Device, alert_text


class WebDevice(Device):
    def __init__(self):
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self._alerts = {}      # id -> بيانات التنبيه (اللي تنرسل للواجهة)
        self._callbacks = {}   # id -> {"taken": fn, "snooze": fn}

    # ---- واجهة Device (يستدعيها الـ scheduler)
    def show_alert(self, med, review, on_taken, on_snooze):
        review = review or {}
        severity = review.get("severity", "unknown")
        public = {
            "kind": "dose",
            "medicine_id": med["id"],
            "title": f"Time for {med['name']}",
            "name": med["name"],
            "dose": med["dose"],
            "benefits": review.get("benefits") or review.get("usage_text") or "",
            "severity": severity,
            "warnings": review.get("warnings", [])[:3] if severity in ("caution", "serious") else [],
            "text": alert_text(med, review),
        }
        with self._lock:
            # إذا نفس الدواء عنده تنبيه ما انجاوب، لا نكرره
            if any(a["kind"] == "dose" and a["medicine_id"] == med["id"] for a in self._alerts.values()):
                return
            self._add(public, {"taken": on_taken, "snooze": on_snooze})

    def show_info(self, title, message):
        with self._lock:
            self._add({"kind": "info", "title": title, "text": message}, {})

    def _add(self, public, callbacks):
        alert_id = next(self._ids)
        public = {"id": alert_id, "created_at": datetime.now().isoformat(timespec="seconds"), **public}
        self._alerts[alert_id] = public
        self._callbacks[alert_id] = callbacks

    # ---- يستخدمها الـ API
    def pending(self):
        with self._lock:
            return [self._alerts[i] for i in sorted(self._alerts)]

    def act(self, alert_id, action, minutes=10):
        """action: taken | snooze | dismiss. يرجع False إذا التنبيه مو موجود."""
        with self._lock:
            alert = self._alerts.pop(alert_id, None)
            callbacks = self._callbacks.pop(alert_id, {})
        if alert is None:
            return False
        # نستدعي الـ callback خارج القفل لأنه ممكن يضيف تنبيه جديد (نفاد الكمية)
        if action == "taken" and "taken" in callbacks:
            callbacks["taken"]()
        elif action == "snooze" and "snooze" in callbacks:
            callbacks["snooze"](minutes)
        return True
