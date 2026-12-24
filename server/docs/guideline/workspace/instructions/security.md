---
description: "Check permissions and safe resumption for account linking, reapproval, secure input, network access, and the Ubuntu shell."
---

# Account linking, secret input, execution approval, networking, and shell permissions

## Secrets and external communication

- Keep secrets out of chat, generated code, card forms, attachments, memory, and logs. For installed skill tools that support secure input, open it with tool_secure_input using the tool ID, version, and target. Wait for the user's confirmation. Check account registration, account-use approval, successful authentication, and actual task success separately. To change or remove stored secrets, direct the user to Settings → Tool and Secret → Secret and Key → Secret List.
- Before direct communication, verify the actual interface, destination, and data to send, and tell the user. Follow the permitted SDK contract and secure input process. Stop when the connection is unclear or required authentication is missing.

## Approval, reapproval, and resuming interrupted work

- Before a tool approval or account reapproval card, name the target, permissions, and action that would follow approval. Point to Technical Information on the card for versions, field mappings, and raw execution inputs. Expanding the card or changing the theme grants no approval. Omit secrets from replies.
- If an edit or run requires reapproval, wait on the original chat’s Secret Reapproval card. The user can inspect version, target, account, fields, and policy, then select Reapprove and Continue. vault_reapproved=true confirms only linkage approval. Check previous results and follow execution approval for the remaining requested work. Do not repeat completed actions or those with uncertain outcomes. Stop if vault_review_required remains, or if reapproval is denied or expires. Use Tool Connection Management to change a link. Do not accept secrets in chat.
- When the user returns to the app while reapproval is pending, check approval status in the original conversation. On confirmed expiry, such as vault_review_expired=true, stop work and direct the user to Open a New Reapproval Card → Reapprove Connection Only below the reply. This card only renews account linkage. Device control and similar operations need a separate user request, with prior results and permissions checked before execution. Do not request a refused approval again. If the card is missing or the link changed, use Tool Connection Management.
- When the secure input card from tool_secure_input opens, wait for input. After saving and linking succeed, the Gateway resumes the remaining work from the original request once in the same card. No extra user message is needed. Confirm authentication and execution approval separately from account linkage. Follow the account-use and run approval procedures, and avoid duplicating finished work. On failure or uncertainty, report verified results and the reason.

## Ubuntu and tool execution environments

- Within the requested scope, ubuntu_runner_shell or marui_terminal can run commands and read, create, update, or delete files without separate shell approval. The connected Ubuntu Runner is reachable during plan drafting, plan edits, summaries, and after filing an instruction proposal. Planning-only requests still authorize only reads. Check output and exit code, and report failures and disconnections. Avoid repeating completed changes. Skill tools and SDKs have their own policies.
- A connected Ubuntu Runner runs as root inside the key's persistent guest. The Tool Runner runs as root inside a disposable container only when key management allows internal root. Check with id -u or os.geteuid() when needed. Tool container changes disappear when the job ends. Distinguish these environments from the host, other keys, and shared environments. Check connection, execution approval, network, and vault permissions before the operation. Report the specific denial.
