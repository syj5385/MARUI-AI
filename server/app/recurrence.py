"""Common KST recurrence for Gateway and signed phone schedules."""
import calendar
from datetime import datetime, timedelta, timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

KST = timezone(timedelta(hours=9))


class Recurrence(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    at: datetime
    repeat: Literal["once", "daily", "weekdays", "weekly", "monthly", "last", "custom", "interval"] = "once"
    interval_minutes: int | None = Field(None,ge=1,le=525600,strict=True)
    days: list[int] = Field(default_factory=list, max_length=7)
    limit: int | None = Field(None, ge=1, le=10000)
    until: datetime | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if (self.repeat=="interval") != (self.interval_minutes is not None):
            raise ValueError("간격 반복은 분 단위 주기가 필요합니다.")
        for key in ("at", "until"):
            value = getattr(self, key)
            if value:
                value = value.replace(tzinfo=KST) if not value.tzinfo else value.astimezone(KST)
                if not 2000 <= value.year <= 2100:
                    raise ValueError("invalid year")
                setattr(self, key, value)
        if self.until and self.until < self.at:
            raise ValueError("invalid end")
        if self.repeat == "custom" and (not self.days or not set(self.days) <= set(range(7))):
            raise ValueError("invalid weekdays")
        return self

    def next_time(self, after):
        if self.repeat=="interval":
            period=self.interval_minutes*60
            start=self.at.timestamp()
            at=start+max(0,int((after-start)//period)+1)*period
            return at if not self.until or at<=self.until.timestamp() else None
        day = max(self.at.date(), datetime.fromtimestamp(after, KST).date())
        for _ in range(33):
            moment = datetime.combine(day, self.at.timetz())
            if self.until and moment > self.until:
                return None
            last = calendar.monthrange(day.year, day.month)[1]
            matches = {
                "daily": True, "weekly": day.weekday() == self.at.weekday(),
                "weekdays": day.weekday() < 5, "monthly": day.day == min(last, self.at.day),
                "last": day.day == last, "custom": day.weekday() in self.days, "once": day == self.at.date()
            }
            if matches[self.repeat] and moment.timestamp() > after:
                return moment.timestamp()
            if self.repeat == "once":
                break
            day += timedelta(days=1)
        return None
