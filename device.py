"""device.py - واجهة الجهاز (الشاشة/الصوت/الأزرار)

Device: الواجهة اللي يتعامل وياها الـ scheduler.
ConsoleDevice: نسخة نصية للتجربة.
لاحقاً: HardwareDevice (Raspberry Pi) أو أي واجهة ثانية تورّث Device وتطبق نفس الدالتين
(LCD + buzzer + أزرار) وباقي المشروع ما يتغير.
"""

SEVERITY_LABEL = {
    "info": "",
    "caution": "⚠️ انتبهي",
    "serious": "🚨 تحذير مهم",
    "unknown": "❔ ما انفحص",
}


class Device:
    def show_alert(self, med, review, on_taken, on_snooze):
        raise NotImplementedError

    def show_info(self, title, message):
        raise NotImplementedError


def alert_text(med, review):
    """نص التنبيه (مشترك بين كل الأجهزة)."""
    lines = [f"💊 وقت الدواء: {med['name']} ({med['dose']})"]
    if review:
        if review.get("benefits"):
            lines.append(f"الفائدة: {review['benefits']}")
        elif review.get("usage_text"):
            lines.append(f"الاستخدام: {review['usage_text']}")
        label = SEVERITY_LABEL.get(review.get("severity"), "")
        if label:
            lines.append(label)
        if review.get("severity") in ("caution", "serious"):
            lines += [f"• {w}" for w in review.get("warnings", [])[:3]]
    return "\n".join(lines)


class ConsoleDevice(Device):
    def show_alert(self, med, review, on_taken, on_snooze):
        print("\n" + "=" * 40 + "\n" + alert_text(med, review) + "\a")
        choice = input("[t] أخذت الجرعة  [s] أجّل 10 دقائق  > ").strip().lower()
        if choice == "t":
            on_taken()
        else:
            on_snooze()

    def show_info(self, title, message):
        print(f"\n[{title}] {message}")
