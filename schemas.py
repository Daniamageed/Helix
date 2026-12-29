"""schemas.py - request validation. Unknown fields are rejected."""

from datetime import date, time
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import (AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints,
                      field_validator, model_validator)

ZONES = available_timezones()


def _no_control(v):
    if any(ord(c) < 32 and c not in "\n\t" or ord(c) == 127 for c in v):
        raise ValueError("Contains characters that are not allowed")
    return v


def Str(max_length, min_length=0):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length),
                     AfterValidator(_no_control)]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _email(v):
    return v.lower()


Email = Annotated[EmailStr, AfterValidator(_email)]
Password = Annotated[str, StringConstraints(min_length=10, max_length=128)]


def _zone(v):
    if v not in ZONES:
        raise ValueError("Unknown timezone")
    return v


Zone = Annotated[str, AfterValidator(_zone)]


class RegisterIn(In):
    email: Email
    password: Password
    full_name: Str(120) = ""
    role: Literal["patient", "clinician"] = "patient"
    language: Literal["en", "ar"] = "en"
    timezone: Zone = "Asia/Baghdad"


class LoginIn(In):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class EmailIn(In):
    email: Email


class TokenIn(In):
    token: Annotated[str, StringConstraints(min_length=20, max_length=100)]


class ResetIn(TokenIn):
    password: Password


class PasswordChangeIn(In):
    current_password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    new_password: Password


class PasswordIn(In):
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class AccountIn(In):
    full_name: Str(120) | None = None
    timezone: Zone | None = None
    language: Literal["en", "ar"] | None = None


class PatientIn(In):
    age: int | None = Field(None, ge=0, le=120)
    sex: Literal["F", "M"] | None = None
    weight_kg: float | None = Field(None, gt=0, le=500)
    conditions: Str(2000) = ""
    allergies: Str(2000) = ""
    other_meds: Str(2000) = ""
    ai_consent: bool = False


class ScheduleIn(In):
    time: time
    frequency: Literal["daily", "weekly", "interval"] = "daily"
    days_of_week: list[Annotated[int, Field(ge=0, le=6)]] | None = None
    interval_days: int | None = Field(None, ge=2, le=90)

    @field_validator("time")
    @classmethod
    def _minute(cls, v):
        if v.tzinfo or v.second or v.microsecond:
            raise ValueError("Use a time like 08:00")
        return v

    @model_validator(mode="after")
    def _shape(self):
        if self.frequency == "weekly":
            if not self.days_of_week:
                raise ValueError("Choose at least one day of the week")
            self.days_of_week = sorted(set(self.days_of_week))
        else:
            self.days_of_week = None
        if self.frequency == "interval":
            if not self.interval_days:
                raise ValueError("Choose the number of days between doses")
        else:
            self.interval_days = None
        return self


class MedicineIn(In):
    name: Str(200, 1)
    dose: Str(120, 1)
    instructions: Str(1000) = ""
    quantity: int = Field(ge=0, le=100_000)
    low_threshold: int = Field(5, ge=0, le=10_000)
    start_date: date | None = None
    end_date: date | None = None
    # `times` (daily) is the short form earlier clients used; `schedules` is the full form.
    times: list[time] | None = None
    schedules: list[ScheduleIn] | None = Field(None, max_length=24)

    @model_validator(mode="after")
    def _schedules(self):
        if self.schedules is None:
            self.schedules = [ScheduleIn(time=t) for t in self.times or []]
        if not 1 <= len(self.schedules) <= 24:
            raise ValueError("Add between 1 and 24 dose times")
        keys = {(x.time, x.frequency, tuple(x.days_of_week or ()), x.interval_days) for x in self.schedules}
        if len(keys) != len(self.schedules):
            raise ValueError("The same dose time is listed twice")
        for i, a in enumerate(self.schedules):
            for b in self.schedules[i + 1:]:
                if a.time == b.time and ("daily" in (a.frequency, b.frequency)
                                         or set(a.days_of_week or ()) & set(b.days_of_week or ())):
                    raise ValueError("Two dose times fall on the same day and hour. Change or remove one of them")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("The end date is before the start date")
        return self


class QuantityIn(In):
    quantity: int = Field(ge=0, le=100_000)


class DoseStatusIn(In):
    status: Literal["taken", "missed", "skipped"]


class SnoozeIn(In):
    minutes: int = Field(10, ge=1, le=120)


class ChatIn(In):
    message: Str(1000, 1)
    medicine_id: int | None = None
    conversation_id: int | None = None


class PhoneIn(In):
    phone: Str(30, 6)
    consent: Literal[True]


class CodeIn(In):
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")]


class NotificationSettingsIn(In):
    whatsapp_enabled: bool | None = None
    email_enabled: bool | None = None
    followup_minutes: Literal[0, 10, 15, 20, 25] | None = None


class PushKeysIn(In):
    p256dh: Str(100, 80)
    auth: Str(40, 20)


class PushIn(In):
    endpoint: Str(1500, 20)
    keys: PushKeysIn


class PushEndpointIn(In):
    endpoint: Str(1500, 20)


class CareLinkIn(In):
    email: Email


class DeviceIn(In):
    name: Str(40, 1)
