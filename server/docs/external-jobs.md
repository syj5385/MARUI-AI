# External jobs

Use a registered pull worker for long-running work outside Gateway. No inbound connection to the worker is needed. The server treats the task as data. Each worker implements a fixed list of operations and is responsible for its own OS sandbox, credential boundaries, validation and external side effects.

## Register a worker

Use HTTPS and an owner API bearer to call `POST /v1/workers`. For example, a document processor could register this scope.

```json
{"worker":"reports","kinds":["summarize","render"],"link_prefix":"https://reports.example.org/results/"}
```

The response contains the worker name and a one-time token. Keep the token outside chat, logs and source control. Give only this token to the worker. Gateway stores its digest, ties it to the enrolling key version and never returns it in lists. Use `GET /v1/workers` to inspect names, allowed kinds and last contact. Registration does not prove a worker is online. The optional HTTPS prefix limits structured result links to one final identifier segment. Worker content is not proof that an external operation succeeded.

A trusted host administrator may instead provide a precomputed SHA-256 digest of a fresh worker token via stdin to `python -m app.register_worker` inside the deployed Gateway container. Supply a JSON object with `owner_id`, `worker_hash` and the same `registration` object. Use an `ew_` prefix and 32 cryptographically random bytes encoded as unpadded URL-safe Base64. No owner bearer is required by the local administrator CLI. Keep Docker and volume access restricted.

Disabling the owner, rotating its API key or disabling the tool stops worker authentication. After a key rotation revoke the old registration before re-enrolling. `DELETE /v1/workers/{name}` removes the worker and cascades to its job and event records. It leaves existing chat messages intact. Stop or verify active work before revocation. Revocation does not undo external effects.

## Submit and control work

In a private interactive conversation the model can select `external_job` only when workers are registered. The tool reads the live owner, session and turn from Gateway. Start and resume use general tool approvals. The model does not receive a worker credential. Use `workers`, `start`, `list`, `status`, `logs`, `cancel` or `resume`. The optional `diagnose` action takes a known turn ID from this chat and returns status and tool error codes without conversation bodies. Never include credentials or unrelated messages in a task.

For direct integrations use an owner API bearer. These calls are explicit owner actions without a second chat prompt. They require an accessible private session and a matching origin turn. Temporary, archived, device-only, shared and automation conversations are excluded.

| Request | Body or query |
| --- | --- |
| POST /v1/external-jobs | JSON with session_id, turn_id, worker, kind and task (1–8000 characters) |
| GET /v1/external-jobs | session_id query, newest 50 jobs |
| GET /v1/external-jobs/{id} | session_id query, current attempt, stage, status and result |
| GET /v1/external-jobs/{id}/logs | session_id query, newest 100 events including earlier attempts |
| POST /v1/external-jobs/{id}/cancel | JSON with session_id and expected_attempt |
| POST /v1/external-jobs/{id}/resume | JSON with session_id and expected_attempt |

One job is allowed per source turn. Repeating the same request returns the original job. Changing the task on that turn conflicts. There is a pending submission limit of 50 per owner. Cancel immediately stops a queued job. Running jobs receive a cancellation request at their next contact. Wait for a terminal state. Explicit resume increments the attempt for cancelled, failed or interrupted jobs with unchanged task and scope. A worker should preserve the local workspace by job ID. It must reconcile uncertain effects before proceeding.

## Worker protocol

Send the separate worker bearer on all four routes. No endpoint accepts a result destination. Do not log the response to a claim.

1. POST `/v1/workers/claim` without a body. A null job means there is no work available. Otherwise persist job_id, kind, task, attempt and lease privately. Only one lease per worker can be active.
2. POST `/v1/workers/jobs/{id}/heartbeat` with attempt and lease well within the 90-second lease. A valid response extends it. Stop safely on action cancel, lost authorization or loss of lease.
3. POST `/v1/workers/jobs/{id}/progress` with the same fields, a strictly increasing integer sequence (1–2000), a stage name and optional message. Before an irreversible write also set irreversible to true. Proceed only after a positive continue response. The server then rejects cancellation. Do not retry uncertain writes.
4. POST `/v1/workers/jobs/{id}/complete` with attempt, lease, status and a summary (1–4000 characters). Allowed states are completed, failed, cancelled, interrupted and blocked. Only successful completion may include a verified url under the registered prefix. After the irreversible boundary use completed or blocked. Retransmit the identical completion only if its acknowledgment was lost.

The final state, event and original conversation message commit together. An identical completion has the same receipt. A stale attempt or different result conflicts. Expiry is checked every 15 seconds and never schedules automatic re-execution. An expired publication becomes blocked for manual reconciliation. Stale reports, including late successes after expiry, cannot overwrite a newer attempt. Retain uncertain outcomes locally for inspection. Normal chat notification preferences still apply. Database delivery does not prove the user saw a device notification.

## Development cards

For marui-review, marui-edit and marui-pr include an optional title of up to 80 characters. Gateway binds a virtual inline attachment to the original turn and returns it in the completed message and transcript. The card reads the current attempt, stage, result and latest 60 events every three seconds while running. It displays reported counts only. The card shows a short outcome and the original chat receives one detailed report per finished attempt, including any verified PR link. Other external jobs retain normal automated result messages.

The reserved attachment only accepts a confirmed cancellation with matching job ID, revision and attempt. Reads never start, cancel or resume work. A stale confirmation cannot cancel a resumed attempt. Reopening a conversation refreshes the card. After publication begins the server rejects cancellation. GitHub links are opened only from the verified result returned through the bound card.

## Development model preferences

A registered local-mac worker with all three Marui task kinds can include a development object in its claim request. It lists models as a mapping from ID to effort names and defaults as a mapping from analysis, edit, pr and review to model and effort pairs. The server validates defaults, keeps owner overrides across catalog refreshes, and returns the effective development settings. Each claimed development job has a profiles snapshot. The independent review profile is included for marui-pr only. A missing user-selected combination fails the attempt before dispatch.

GET /v1/settings/development-models returns the catalog, profiles and revision for the current owner or an empty object before enrollment. PUT accepts the current revision and role with model and/or effort. To clear overrides send reset=true and the revision, optionally with one role. An outdated revision returns 409. Reload before choosing again. All settings are tied to the worker registration and are removed on revocation.

In a private interactive chat use external_job with action models, then set_model with the current revision for an explicit user change. The normal tool approval policy applies. Chat and auxiliary model defaults are independent.
