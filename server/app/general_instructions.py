"""Human conversation boundary and storage opt-outs."""
import json
import re
from typing import Annotated
from pydantic import AfterValidator, StringConstraints
def _instruction_text(value):
    if "\x00" in value:
        raise ValueError("Invalid Markdown")
    return value


InstructionText = Annotated[str, StringConstraints(strip_whitespace=True), AfterValidator(_instruction_text)]
QUOTED_TEXT = re.compile(r'```[\s\S]*?(?:```|\Z)|~~~[\s\S]*?(?:~~~|\Z)|^\s*>[^\n]*|\x60[^\x60\n]*\x60|"[^"\n]*"|“[^”\n]*”|‘[^’\n]*’', re.MULTILINE)
KOREAN_LOCAL_ONLY = re.compile(r"(?<!\w)이번(?:에)?만(?!\w)|(?:이번|이|현재)\s*(?:한\s*번|대화|세션|채널|답변|요청)\s*(?:에서)?\s*만")
def general_session_message(turn):
    if any(turn.get(key) for key in ("ephemeral", "managed_service_id", "service_task_id",
                                     "service_connection_id", "marui_request_id")):
        return None
    value = json.loads(turn["input"])
    message = value.get("message") if isinstance(value, dict) else value
    return message if isinstance(message, str) else None


def visible_request(message):
    return QUOTED_TEXT.sub(" ",message).strip()


MEMORY_OPT_OUT = re.compile(
    r"(?:기억|저장|반영|업데이트)\s*(?:하지\s*(?:말|마|않|못)|하면\s*안)|"
    r"(?:do not|never) (?:automatically )?(?:remember|save|store|update)", re.IGNORECASE,
)
MEMORY_DISABLED = re.compile(
    r"자동\s*(?:기억|저장).{0,8}(?:끄|꺼|금지|사용\s*안)|"
    r"자동(?:으로)?\s*(?:기억|저장|반영|업데이트)\s*(?:하지\s*(?:말|마|않|못)|하면\s*안)|"
    r"(?:do not|never) automatically (?:remember|save|store|update)|disable automatic memory", re.IGNORECASE,
)


def memory_veto(visible):
    return bool(KOREAN_LOCAL_ONLY.search(visible) or MEMORY_OPT_OUT.search(visible) or MEMORY_DISABLED.search(visible))




EXPLICIT_MEMORY_WRITE = re.compile(
    r"장기\s*기억(?:에|을|에서)?\s*(?:기억|저장|수정|갱신|업데이트|추가|기록)\s*(?:해\s*(?:줘|주세요|주십시오|줄래)|하세요)"
    r"|(?:^|[.!?]\s+)(?:please\s+)?(?:remember|save|update|record)\b.{0,200}\b(?:long-term memory|memory)\b",
    re.IGNORECASE,
)
def explicit_fact_memory_request(text):
    return bool(EXPLICIT_MEMORY_WRITE.search(text) or re.search(
        r"기억\s*해\s*(?:줘|주세요|주십시오|주실래요|줄래|둬|두세요|놔|놔줘|둬줘|두어줘|두면 좋겠어)(?=$|[\s.!?。])"
        r"|\b(?:and|please|then)\s+remember\b|^remember\b", text, re.I,
    ))
