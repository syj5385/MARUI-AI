"""Native-only operations for signed general chat and device-initiated schedules."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .skill_runtime import tool_spec
from .recurrence import Recurrence, KST


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, populate_by_name=True)
    start: int | None = Field(None, alias="from", ge=0)
    to: int | None = Field(None, ge=1)
    source: str | None = Field(None, max_length=240)
    direction: Literal["receivedSms", "sentSms", "receivedMms", "sentMms"] | None = None
    query: str | None = Field(None, max_length=200)
    id: str | None = Field(None, max_length=64)
    limit: int = Field(30, ge=1, le=50)
    offset: int = Field(0, ge=0, le=100000)


DESCRIPTIONS = {
    "notification_list": "허용한 앱 알림을 패키지명·기간·본문으로 조회합니다.",
    "sms_list": "허용한 SMS와 MMS 텍스트를 상대 번호·방향·기간으로 조회합니다.",
    "notification_delete": "단말에서 선택을 확인한 앱 알림 복사본만 삭제합니다.",
    "sms_delete": "단말에서 선택을 확인한 문자 복사본만 삭제합니다. 실제 문자함은 변경하지 않습니다.",
    "mobile_summary": "허용된 앱 알림과 문자 출처별 수집 건수를 확인합니다.",
}
SPECS = [tool_spec(name, text + " 해당 Android 설치에서 시작한 개인 작업 전용입니다. "
                   "키와 단말 권한이 모두 필요합니다. 실패나 누락을 빈 결과로 해석하지 마세요.",
                   Query.model_json_schema()) for name, text in DESCRIPTIONS.items()]


class ChatQuery(Query):
    analysis: str | None = Field(None, min_length=1, max_length=1000)


CHAT_SPECS = [tool_spec(name, text + " 이 기기의 일반 대화에서 직접 호출합니다. "
    "from과 to는 밀리초 단위 시각, source는 전화번호 또는 앱 패키지명입니다. "
    "목록 원문은 단말의 ‘기록 보기’로 표시합니다. 내용 확인·요약·계산이 필요하면 analysis에 구체적인 분석 목표를 넣으세요. "
    "결과가 불확실한 삭제를 반복하지 마세요.", ChatQuery.model_json_schema()) for name,text in DESCRIPTIONS.items()]


class ScheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=80)
    kind: Literal["sms", "notification", "both"]
    clock: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    goal: str = Field(min_length=1, max_length=1600)
    notify: bool = True
    repeat: Literal["once", "daily"]
    date: str | None = Field(None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")

    @model_validator(mode="after")
    def validate_date(self):
        if (self.repeat == "once") != (self.date is not None):
            raise ValueError("A date is required only for a one-time review.")
        if self.date:
            from datetime import datetime
            from .schedules import KST
            if datetime.fromisoformat(self.date+"T"+self.clock).replace(tzinfo=KST) <= datetime.now(KST):
                raise ValueError("The selected time has passed.")
        return self


SCHEDULE = "mobile_schedule"
PHONE_LIFECYCLE = (
    "Phone schedules survive chat expiry and deletion. Use 예약 관리 on the originating phone to confirm recovery from the next future time and 예약 실행 내역 for results. "
    "Updated Android clients group local results under the original question when the topic is available. Do not repost them. "
)
SCHEDULE_GUIDE = (
    PHONE_LIFECYCLE +
    "For an explicit one-time or daily review of collected smartphone SMS or app notifications, use mobile_schedule "
    "only when available in signed Android general chat. Never substitute schedule_tools or a reminder. "
    "Propose a read-only review on this phone, never execute it now. Use clock HH:mm KST, "
    "repeat=once with a future date YYYY-MM-DD in KST or repeat=daily without date. "
    "Never convert one-time to daily. Ask if timing is unclear. Use kind sms, notification or both, title and goal in the user's language, notify=true unless declined. "
    "The normal window is the prior 24 hours. No deletion or external writes. "
    "The user must confirm on the phone. Only saved=true confirms registration. "
    "Updated Android clients show the active card in the original chat. "
    "Use 예약 실행 내역 to check results on the originating phone. A saved schedule is not a completed run. "
    "On cancellation stop. If uncertain, check 예약 관리 on the phone and never retry automatically."
)
SCHEDULE_SPEC = tool_spec(SCHEDULE, "스마트폰 문자·앱 알림 한 번 또는 매일 분석 예약. " + SCHEDULE_GUIDE,
                          ScheduleRequest.model_json_schema())


class PhoneReview(BaseModel):
    automate: bool = False
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    kind: Literal["sms","notification","both"]
    goal: str = Field(min_length=1,max_length=1600)


class PhoneSchedule(Recurrence):
    location: Literal["this_phone"]
    kind: Literal["tool"]
    title: str = Field(min_length=1,max_length=80)
    notify: bool = Field(True,strict=True)
    tool: PhoneReview

    def proposal(self):
        from datetime import datetime
        if self.at.second or self.at.microsecond or not self.next_time(datetime.now(KST).timestamp()):
            raise ValueError("No future minute")
        rule = self.model_dump(mode="json",include=set(Recurrence.model_fields),exclude_none=True)
        return dict(title=self.title,notify=self.notify,clock=self.at.strftime("%H:%M"),
                    rule=rule,**self.tool.model_dump(exclude_defaults=True))


PHONE_GUIDE = (
    PHONE_LIFECYCLE +
    "On this signed Android general chat, schedule a read-only SMS or app notification review with "
    'schedule_tools action=create and exactly one spec: {"kind":"tool","location":"this_phone",'
    '"title":"...","at":"YYYY-MM-DDTHH:mm+09:00","repeat":"interval","interval_minutes":60,'
    '"tool":{"kind":"sms|notification|both","goal":"..."}}. Use the requested first KST minute, '
    "repeat once/daily/weekdays/weekly/monthly/last/custom (days Mon=0)/interval (interval_minutes 1..525600), "
    "optional limit, until, notify (default true). Each interval reviews its preceding period, other rules 24h. "
    "Do not mix locations or execute now. Require confirmation on the originating phone. "
    "Only saved=true confirms registration. Check the local card and inbox. On cancellation stop. If uncertain, "
    "check phone schedules without retrying or substituting a reminder. Manage existing phone schedules on the phone. "
)

AUTOMATION_GUIDE = (
    "For an explicit request to automate follow-up actions from phone records, set tool.automate=true "
    "inside the this_phone spec. Include conditions, intended actions, destination and minimal necessary "
    "fields in goal. Specify the receipt window and resolve ambiguous destinations before saving. "
    "Up to five calls per run from eligible tools, scoped to the confirmed goal before reading records. "
    "Check receipt time separately from event time. Verify writes and never replay uncertain ones. No raw record forwarding. Default to read-only "
    "for summaries. Saving authorizes future actions, not proof of execution. Check the phone inbox."
)
