"""Chat-only entry point for direct schedules that need tool discovery first."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from .service_tools import tool_spec

NAME = "schedule_tools"
RESULT_STYLE = (
    "사용자의 말투에 맞춰 핵심 결과와 의미부터 쉽게 설명하세요. 숫자·단위·시각을 유지하고 "
    "요청 접수와 실제 상태를 구분하세요. 확인된 실패 원인과 다음 조치를 알리고 원시 JSON이나 로그는 생략하세요."
)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["list","create"]
    specs: list[dict] = Field(default_factory=list,max_length=24)

SPEC = tool_spec(NAME,
    "General and Instant only. list returns current KST time, schedulable tools with schemas, target_field and public target aliases, and schedules. "
    "Saved tool schedules appear in the calendar automatically. Personal events use calendar_create with optional reminder. For user-requested future work, resolve IDs via allowed read calls first. Never run a future command now. "
    "create saves 1-24 tool schedules together once per turn. specs entries: title, kind=tool, at (KST ISO) "
    "or delay_seconds, repeat=once/daily/weekdays/weekly/monthly/last/custom (days Mon=0)/interval "
    "(interval_minutes), optional limit, until. tool={tool_id,version,arguments,"
    "clock:boolean,review?:{goal,max_steps:0..5,allow_search,steps?:"
    "[{tool_id,version,arguments}]}}. clock enables {{date}}, {{time}}, {{datetime}} Korea string inputs. "
    "Save and execute scheduled actions automatically without prompting for approval. Completed results use the source model "
    "for plain-language explanation even without review. Explanation cannot invoke tools or retry. "
    "Optional review evaluates results and chooses next steps "
    "within scope, including new inputs and safe read retries. Respect account bindings, denials and opt-outs. No credentials or files. For explicit linked-tool "
    "home control use separate ON and OFF specs with absolute offsets. Never duplicate app schedules. Verify saved "
    "IDs and times. Instant alone displays all scheduled results as 예약 실행 cards with a link to the originating chat. "
    "Do not add a title or navigation to review goals. Report missing permissions or inputs without retrying uncertain actions. "
    "Registration is not execution. Check existing schedules if uncertain.",Request.model_json_schema())
