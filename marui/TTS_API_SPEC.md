# Marui LLM Gateway — `POST /v1/tts` 구현 요청서

Marui Android 앱(`com.home.edjooyyjunmarui`)의 AI 비서 음성 응답을 위해, 기존 **Marui LLM Gateway 서버(FastAPI / uvicorn + Caddy)**에 무료 신경망 한국어 TTS(`edge-tts`) 엔드포인트를 추가합니다.

> **참고**: Microsoft Edge Neural TTS(`edge-tts`)를 사용하므로 Codex/Antigravity API 쿼터나 별도 유료 API 키를 사용하지 않습니다.

---

## 1. 엔드포인트 스펙

### 요청 (Request)
- **Method & Path**: `POST /v1/tts`
- **인증**: 기존 Gateway의 일반 Bearer 키 인증 정책을 그대로 적용 (`Authorization: Bearer <GATEWAY_KEY>`)
  - 키의 백엔드 권한(Codex / Antigravity)과 무관하게 유효한 일반 Gateway 키라면 호출 가능하도록 허용
- **Headers**:
  - `Authorization: Bearer <GATEWAY_KEY>`
  - `Content-Type: application/json`
  - `Accept: audio/mpeg`
- **Body (JSON)**:
  ```json
  {
    "text": "안녕하세요, 은주영준마루이뱀톨집의 인공지능 비서 마루이입니다.",
    "voice": "ko-KR-SunHiNeural",
    "rate": "+0%"
  }
  ```

| 필드 | 타입 | 필수 여부 | 기본값 | 설명 |
| --- | --- | --- | --- | --- |
| `text` | `string` | 필수 | - | 음성으로 변환할 텍스트 (공백 제외 1~2000자 권장) |
| `voice` | `string` | 선택 | `"ko-KR-SunHiNeural"` | Edge Neural TTS 음성 ID |
| `rate` | `string` | 선택 | `"+0%"` | 말하기 속도 (`^[+-]\d{1,3}%$`, 예: `"-15%"`, `"+0%"`, `"+15%"`, `"+30%"`) |

#### Android 앱에서 사용하는 기본 목소리 & 속도 목록
- **Voice**:
  - `ko-KR-SunHiNeural` (선희 · 여성, 기본값)
  - `ko-KR-InJoonNeural` (인준 · 남성)
  - `ko-KR-HyunsuMultilingualNeural` (현수 · 남성)
- **Rate**: `"-15%"`, `"+0%"`, `"+15%"`, `"+30%"`

---

### 응답 (Response)
- **성공 (`200 OK`)**:
  - `Content-Type: audio/mpeg`
  - `Cache-Control: no-store`
  - **Body**: 생성된 MP3 오디오 바이너리 (비어 있지 않아야 함)
- **오류 응답** (기존 Gateway JSON 오류 형식 유지):
  - `401 Unauthorized`: Gateway 키 누락 또는 유효하지 않음
  - `422 Unprocessable Entity` / `400 Bad Request`: `text`가 비어 있거나 길이 초과, 잘못된 `rate` 형식 등
  - `502 Bad Gateway` / `503 Service Unavailable`: Microsoft Edge TTS 업스트림 통신 실패 또는 빈 오디오 반환

---

## 2. 패키지 설치 및 참고 구현 (FastAPI)

### 의존성 설치
서버 실행 환경(가상환경)에 `edge-tts`를 추가합니다:
```bash
pip install edge-tts
```
*(프로젝트에 `requirements.txt` 또는 `pyproject.toml`이 있다면 함께 반영해 주세요.)*

### 구현 예시
```python
import asyncio
import re
import edge_tts
from fastapi import HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

RATE_PATTERN = re.compile(r"^[+-]\d{1,3}%$")
ALLOWED_VOICES = {
    "ko-KR-SunHiNeural",
    "ko-KR-InJoonNeural",
    "ko-KR-HyunsuMultilingualNeural",
}


class TtsRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    voice: str = Field(default="ko-KR-SunHiNeural")
    rate: str = Field(default="+0%")


@app.post("/v1/tts")
async def synthesize_tts(req: TtsRequest):  # 기존 Gateway Bearer 인증 의존성 연결
    cleaned = req.text.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="text must not be empty")

    voice = req.voice.strip() or "ko-KR-SunHiNeural"
    if voice not in ALLOWED_VOICES:
        voice = "ko-KR-SunHiNeural"

    rate = req.rate.strip() or "+0%"
    if not RATE_PATTERN.match(rate):
        raise HTTPException(status_code=422, detail="invalid rate format (expected e.g. +0%, -15%, +15%)")

    try:
        communicate = edge_tts.Communicate(cleaned, voice=voice, rate=rate)
        audio = bytearray()

        async def _collect():
            async for chunk in communicate.stream():
                if chunk.get("type") == "audio":
                    audio.extend(chunk["data"])

        await asyncio.wait_for(_collect(), timeout=20.0)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="TTS synthesis timed out")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"TTS synthesis failed: {e}")

    if not audio:
        raise HTTPException(status_code=502, detail="TTS returned empty audio")

    return Response(
        content=bytes(audio),
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )
```

---

## 3. 확인 및 검증 체크리스트

1. **인증 미들웨어/라우터 확인**: 기존 `/v1/*` 경로가 모두 동일한 Gateway Bearer 키 검증과 Caddy 리버스 프록시를 타는지 확인
2. **비동기 동작**: `edge_tts.Communicate(...).stream()`은 `async`이므로 FastAPI 이벤트 루프를 블로킹하지 않음
3. **`curl` 검증**:
   ```bash
   curl -sS -k -w "\nHTTP %{http_code} | Content-Type: %{content_type} | Size: %{size_download} bytes\n" \
     -H "Authorization: Bearer $GATEWAY_KEY" \
     -H "Content-Type: application/json" \
     -d '{"text":"안녕하세요, 마루이 음성 테스트입니다.","voice":"ko-KR-SunHiNeural","rate":"+0%"}' \
     -o /tmp/marui_tts_test.mp3 \
     "https://localhost:5447/v1/tts"
   ```
   - 기대 결과: `HTTP 200`, `Content-Type: audio/mpeg`, 파일 크기 수 KB 이상, `/tmp/marui_tts_test.mp3` 정상 재생
4. **문서 업데이트 (선택)**: `/homes#reference` 지원 API 표에 `POST /v1/tts` 항목 추가
