# 채팅 관련 HTTP 경로

서버 라우트에서 추출한 후보 목록이다. 웹 전용과 Android 알림 경로를 포함한다. 본문은 [요청 스키마](requests.json)의 components.schemas 또는 각 경로의 requestBody를 따른다. 응답에 빈 스키마가 있으면 형식 미지정이다. 권한과 상태별 제약은 [연동 설계](../04-protocol.md)를 함께 본다.

|메서드|경로|쿼리와 명시적 헤더|본문|서버 근거|
|---|---|---|---|---|
|GET|`/conversions/update.md`|—|—|`app/main.py:1081`|
|GET|`/v1/antigravity/models`|details|—|`app/main.py:3254`|
|POST|`/v1/browser/login`|—|—|`app/main.py:1101`|
|POST|`/v1/browser/logout`|—|—|`app/main.py:1119`|
|GET|`/v1/capabilities`|—|—|`app/main.py:3185`|
|GET|`/v1/managed-services`|—|—|`app/main.py:2465`|
|POST|`/v1/managed-services`|—|ManagedServiceCreate|`app/main.py:2504`|
|GET|`/v1/managed-services/workspace-template`|service_id|—|`app/main.py:2494`|
|GET|`/v1/models`|details|—|`app/main.py:3204`|
|GET|`/v1/services/tasks/{task_id}`|—|—|`app/main.py:2798`|
|GET|`/v1/services/tasks/{task_id}/activity`|after|—|`app/main.py:2749`|
|GET|`/v1/sessions`|status, backend, limit, offset, marui_only|—|`app/main.py:3528`|
|POST|`/v1/sessions`|—|Create|`app/main.py:3358`|
|GET|`/v1/sessions/automation/messages`|sid, after|—|`app/schedules.py:1111`|
|GET|`/v1/sessions/automation/notifications`|after|—|`app/schedules.py:1062`|
|POST|`/v1/sessions/automation/occurrences/{rid}/deliver`|target|—|`app/schedules.py:1024`|
|GET|`/v1/sessions/automation/overview`|—|—|`app/schedules.py:1003`|
|GET|`/v1/sessions/automation/push`|—|—|`app/schedules.py:1068`|
|PUT|`/v1/sessions/automation/push`|—|object|`app/schedules.py:1073`|
|DELETE|`/v1/sessions/automation/runs`|—|—|`app/schedules.py:1099`|
|GET|`/v1/sessions/automation/runs`|before, category|—|`app/schedules.py:1082`|
|POST|`/v1/sessions/automation/seen`|—|array|`app/schedules.py:1125`|
|PUT|`/v1/sessions/automation/settings`|keep_web_push|Settings|`app/schedules.py:1042`|
|PUT|`/v1/sessions/automation/settings/guidance`|—|GuidanceEdit|`app/schedules.py:1052`|
|GET|`/v1/sessions/automation/tools/{sid}`|—|—|`app/schedules.py:1018`|
|POST|`/v1/sessions/instant`|—|—|`app/main.py:3318`|
|PUT|`/v1/sessions/instant`|—|InstantSettings|`app/main.py:3342`|
|DELETE|`/v1/sessions/instant/history`|—|—|`app/main.py:4124`|
|DELETE|`/v1/sessions/{session_id}`|—|—|`app/main.py:4021`|
|GET|`/v1/sessions/{session_id}`|—|—|`app/main.py:3584`|
|PATCH|`/v1/sessions/{session_id}`|—|Edit|`app/main.py:3777`|
|POST|`/v1/sessions/{session_id}/chat`|—|Chat|`app/main.py:3793`|
|POST|`/v1/sessions/{session_id}/fork`|—|선택형|`app/main.py:4025`|
|GET|`/v1/sessions/{session_id}/history`|limit, offset, include_incomplete, before|—|`app/main.py:4204`|
|POST|`/v1/sessions/{session_id}/marui/requests`|—|MaruiRequest|`app/main.py:3643`|
|GET|`/v1/sessions/{session_id}/marui/requests/{request_id}`|—|—|`app/main.py:3674`|
|GET|`/v1/sessions/{session_id}/options`|—|—|`app/main.py:4116`|
|PATCH|`/v1/sessions/{session_id}/options`|—|AgentOptions|`app/main.py:4120`|
|POST|`/v1/sessions/{session_id}/resume`|—|—|`app/main.py:4013`|
|GET|`/v1/sessions/{session_id}/schedules`|—|—|`app/schedules.py:1135`|
|POST|`/v1/sessions/{session_id}/schedules`|—|Spec|`app/schedules.py:1162`|
|PUT|`/v1/sessions/{session_id}/schedules`|—|Channel|`app/schedules.py:1142`|
|POST|`/v1/sessions/{session_id}/schedules/command`|—|RequestText|`app/schedules.py:1150`|
|PUT|`/v1/sessions/{session_id}/schedules/{key}`|—|Spec|`app/schedules.py:1166`|
|POST|`/v1/sessions/{session_id}/schedules/{key}/{verb}`|—|—|`app/schedules.py:1188`|
|DELETE|`/v1/sessions/{session_id}/service`|—|—|`app/main.py:2583`|
|POST|`/v1/sessions/{session_id}/service-pause`|—|—|`app/main.py:2566`|
|POST|`/v1/sessions/{session_id}/service-restart`|—|선택형|`app/main.py:2577`|
|POST|`/v1/sessions/{session_id}/service-resume`|—|선택형|`app/main.py:2571`|
|PATCH|`/v1/sessions/{session_id}/service-settings`|—|ManagedServiceUpdate|`app/main.py:2538`|
|GET|`/v1/sessions/{session_id}/service-workspace/documents`|—|—|`app/main.py:2619`|
|GET|`/v1/sessions/{session_id}/service-workspace/documents/{name:path}`|—|—|`app/main.py:2623`|
|PUT|`/v1/sessions/{session_id}/service-workspace/documents/{name:path}`|—|GeneralMemoryPutBody|`app/main.py:2627`|
|PUT|`/v1/sessions/{session_id}/service-workspace/uploads/{name:path}`|—|DocumentPart|`app/main.py:2631`|
|GET|`/v1/sessions/{session_id}/tool-jobs`|—|—|`app/main.py:1614`|
|POST|`/v1/sessions/{session_id}/tool-jobs`|—|ToolRun|`app/main.py:1567`|
|POST|`/v1/sessions/{session_id}/tool-jobs/{job_id}/answer`|—|object|`app/main.py:1595`|
|POST|`/v1/sessions/{session_id}/tool-jobs/{job_id}/cancel`|—|—|`app/main.py:1650`|
|GET|`/v1/sessions/{session_id}/turns/{turn_id}`|—|—|`app/main.py:4213`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/approvals/{approval_id}`|—|ToolDecision|`app/main.py:4786`|
|GET|`/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}`|preview, original_image|—|`app/main.py:4633`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}/actions/{action_id}`|—|Invocation|`app/main.py:4441`|
|GET|`/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}/controls`|—|—|`app/main.py:4327`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}/expense/{operation}`|—|Invocation|`app/main.py:4421`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}/live`|—|—|`app/main.py:4578`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}/player/review`|—|—|`app/main.py:4520`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}/player/start`|—|object|`app/main.py:4549`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}/secure/challenge`|—|—|`app/main.py:4374`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}/secure/deliver`|—|object|`app/main.py:4383`|
|GET|`/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}/state`|—|—|`app/main.py:4403`|
|PUT|`/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}/state`|—|StateUpdate|`app/main.py:4411`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/cancel`|—|—|`app/main.py:4771`|
|GET|`/v1/sessions/{session_id}/turns/{turn_id}/events`|Last-Event-ID|—|`app/main.py:4876`|
|GET|`/v1/sessions/{session_id}/turns/{turn_id}/images/{source}/{position}`|—|—|`app/main.py:4273`|
|GET|`/v1/sessions/{session_id}/turns/{turn_id}/live-frame`|job_id|—|`app/main.py:4294`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/plan`|—|PlanDecision|`app/main.py:4225`|
|GET|`/v1/sessions/{session_id}/turns/{turn_id}/progress`|—|—|`app/main.py:4839`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/retry`|—|—|`app/main.py:4257`|
|POST|`/v1/sessions/{session_id}/turns/{turn_id}/send-now`|—|—|`app/main.py:4721`|
|GET|`/v1/settings/general`|—|—|`app/main.py:2096`|
|PUT|`/v1/settings/general`|—|GeneralSettingsEdit|`app/main.py:2103`|
|DELETE|`/v1/settings/general/cache`|service_id|—|`app/main.py:2148`|
|GET|`/v1/settings/general/runner/channels`|—|—|`app/main.py:2047`|
|GET|`/v1/settings/general/runner/download/{number}`|—|—|`app/main.py:2004`|
|GET|`/v1/settings/general/runner/execution`|—|—|`app/main.py:2075`|
|GET|`/v1/settings/general/runner/files`|**channel**, path, q, sort, offset, trash|—|`app/main.py:1965`|
|POST|`/v1/settings/general/runner/files`|—|RunnerChange|`app/main.py:1978`|
|GET|`/v1/settings/general/runner/storage`|—|—|`app/main.py:2058`|
|POST|`/v1/settings/general/runner/upload`|—|RunnerChange|`app/main.py:1978`|
|PUT|`/v1/settings/general/runner/{channel}`|—|RunnerChannelEdit|`app/main.py:2082`|
|GET|`/v1/settings/memory/documents`|—|—|`app/main.py:2188`|
|GET|`/v1/settings/memory/documents/{name:path}`|—|—|`app/main.py:2196`|
|PUT|`/v1/settings/memory/documents/{name:path}`|—|GeneralMemoryPutBody|`app/main.py:2214`|
|PUT|`/v1/settings/memory/uploads/{name:path}`|—|DocumentPart|`app/main.py:2204`|
|GET|`/v1/settings/workspace-permissions`|—|—|`app/main.py:2160`|
|PUT|`/v1/settings/workspace-permissions`|—|GeneralMemoryPutBody|`app/main.py:2165`|
|GET|`/v1/skills`|—|—|`app/main.py:1903`|
|POST|`/v1/skills`|—|SkillImport|`app/main.py:1538`|
|PUT|`/v1/skills`|—|KeySkillsEdit|`app/main.py:1907`|
|PUT|`/v1/skills/brave-key`|—|BraveKeyEdit|`app/main.py:1912`|
|GET|`/v1/skills/export`|**skill_id**, **revision**, tool_id, backup|—|`app/main.py:1462`|
|GET|`/v1/tool-library`|—|—|`app/main.py:1797`|
|PUT|`/v1/tool-library/approval`|—|ExecutionEdit|`app/main.py:1826`|
|GET|`/v1/tool-library/diagnostics`|—|—|`app/main.py:1664`|
|POST|`/v1/tool-library/diagnostics`|—|app__tool_diagnostics__Request|`app/main.py:1669`|
|PUT|`/v1/tool-library/first-use`|—|array|`app/main.py:1815`|
|GET|`/v1/tool-library/history`|**tool_id**, before|—|`app/main.py:1868`|
|GET|`/v1/tool-library/optimization`|—|—|`app/main.py:1748`|
|POST|`/v1/tool-library/optimization`|—|app__tool_optimization__Request|`app/main.py:1759`|
|PUT|`/v1/tool-library/optimization`|—|Policy|`app/main.py:1753`|
|GET|`/v1/tool-library/packages`|—|—|`app/main.py:1719`|
|GET|`/v1/tool-library/proposals`|—|—|`app/main.py:1742`|
|POST|`/v1/tool-library/restore`|—|ToolRestore|`app/main.py:1879`|
|POST|`/v1/tool-library/retest`|**tool_id**, **version**|—|`app/main.py:1678`|
|PUT|`/v1/tool-library/rules`|—|ToolRuleEdit|`app/main.py:1834`|
|GET|`/v1/tool-library/sdk`|—|—|`app/main.py:1734`|
|GET|`/v1/tool-library/sessions`|—|—|`app/main.py:1769`|
|POST|`/v1/tool-library/sessions`|—|선택형|`app/main.py:1786`|
|GET|`/v1/tool-library/shares`|—|—|`app/main.py:1489`|
|POST|`/v1/tool-library/shares`|**tool_id**, **version**|—|`app/main.py:1499`|
|PUT|`/v1/tool-library/shares`|**id**, **action**|—|`app/main.py:1512`|
|GET|`/v1/tool-library/source`|**version**, tool_id, session_id, skill_id|—|`app/main.py:1774`|
|GET|`/v1/tool-library/vault`|—|—|`app/main.py:1692`|
|POST|`/v1/tool-library/vault`|—|object|`app/main.py:1701`|
