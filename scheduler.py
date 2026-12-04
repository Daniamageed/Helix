"""scheduler.py - يفحص الأوقات ويطلّع التنبيهات عبر الجهاز (device)

ما يعرف إذا الجهاز شاشة كمبيوتر أو Raspberry Pi: يتعامل بس مع واجهة Device.
"""

from datetime import datetime, timedelta

import database as db

SNOOZE_MINUTES = 10
GRACE_MINUTES = 30   # بعدها الجرعة اللي ما انأخذت تنحسب فائتة (missed)


class Scheduler:
    def __init__(self, device, now_fn=datetime.now):
        self.device = device
        self.now = now_fn
        self._alerted = set()   # (medicine_id, تاريخ اليوم, HH:MM) حتى ما يتكرر التنبيه
        self._snoozed = []      # (وقت التذكير، medicine_id)
        self.on_missed = None   # دالة اختيارية تُستدعى لكل جرعة فائتة (مثلاً إشعار Telegram للطبيب)

    def tick(self):
        """يُستدعى كل 30 ثانية تقريباً."""
        now = self.now()
        hhmm, today = now.strftime("%H:%M"), now.date().isoformat()

        # الجرعات اللي طولت بدون رد تصير فائتة
        for event in db.expire_events(GRACE_MINUTES, now):
            if self.on_missed:
                self.on_missed(event)

        for med in db.medicines_due_at(hhmm):
            key = (med["id"], today, hhmm)
            if key not in self._alerted:
                self._alerted.add(key)
                db.record_due(med["id"], now.replace(second=0, microsecond=0))
                self._alert(med)

        due_now = [s for s in self._snoozed if s[0] <= now]
        self._snoozed = [s for s in self._snoozed if s[0] > now]
        for _, med_id in due_now:
            med = db.get_medicine(med_id)
            if med:
                self._alert(med)

        self._alerted = {k for k in self._alerted if k[1] == today}

    def _alert(self, med):
        self.device.show_alert(
            med,
            db.get_review(med["id"]),
            on_taken=lambda: self.taken(med["id"]),
            on_snooze=lambda minutes=SNOOZE_MINUTES: self.snooze(med["id"], minutes),
        )

    def taken(self, med_id):
        remaining = db.take_dose(med_id)
        if remaining is not None:
            db.mark_event_taken(med_id, self.now())
        med = db.get_medicine(med_id)
        if remaining is not None and med and remaining <= med["low_threshold"]:
            self.device.show_info(
                "Low stock",
                f"{med['name']}: بقى {remaining} جرعة فقط. وقت تشترين علبة جديدة.",
            )
        return remaining

    def snooze(self, med_id, minutes=SNOOZE_MINUTES):
        self._snoozed.append((self.now() + timedelta(minutes=minutes), med_id))
