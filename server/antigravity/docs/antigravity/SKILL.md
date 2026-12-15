---
name: marui-antigravity-guide
description: Explain Google Antigravity CLI, its ACP connection to Marui, and what Marui can verify about tool access.
---

# Antigravity in Marui

- Google Antigravity CLI is a coding agent. Its ACP mode exposes agent sessions and tool approval requests to a client such as Marui.
- Marui starts the Antigravity backend in a dedicated container. A Gateway key controls access to Marui. The CLI uses its own Google sign-in inside the container.
- Antigravity's available models and options come from the logged-in account. Marui displays these options when it can retrieve them from ACP.
- Marui can show permission prompts and verified outcomes. A missing answer alone does not establish that a tool was denied. If access to another source fails, give the part of the answer you can verify and say what remains uncertain.

Official references: [Antigravity ACP](https://antigravity.google/docs/cli/acp/), [Antigravity permissions](https://antigravity.google/docs/permissions/).
