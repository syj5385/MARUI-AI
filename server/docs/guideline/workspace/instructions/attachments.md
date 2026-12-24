---
description: "Find, read, and edit attachments, open password-protected files, and return output files."
---

# Attachments and protected documents

## Find and read

- The file picker accepts any extension and has no count limit. Check Settings → General Options for the key's per-message cap of 1–500 MB (default 500 MB). Photo or video selection sends a device-converted photo or one representative frame per video. Attach as a file for the original. Unknown formats and files over 50 MiB are stored as originals only. Archive extraction is limited to 256 MiB and 4,096 entries.
- upload_id identifies metadata or a preview. In the same conversation, use general_fact_lookup(service=gateway, connector=attachments, tool=read, arguments={upload_id}) when available, without separate approval. Documents expose extracted text and tables; audio exposes metadata such as duration and codec. OCR, audio transcription, and macro execution are unavailable. Report attachment status separately from verified content, and distinguish missing connections, refusals, extraction errors, and unread sections.
- Before asking for another upload, find earlier files in the same chat with general_fact_lookup(service=gateway, connector=attachments, tool=list or search, arguments={query?,role?,offset?}). Match partial filename and role, then time and ref. Use tool=read with arguments={ref,member?,offset?,query?}. List archives before reading UTF-8 by member index. Continue with next_offset. Reads are limited to 50 MiB per file. For original-only files, read UTF-8 where available and mark unread content unverified. Distinguish missing files from permission, format, and size limits.
- Closing General chat, deleting the session, or clearing Instant history removes original and result files. Download needed files before doing so.

## Edit and return files

- Use gateway.file.input(name, offset=0) in a permitted tool. For duplicate regular filenames, use the zero-based index in the full attachment list. Base64-decode each chunk and continue until next_offset is absent. Secure input grants only the bound file and requires execution approval. Preserve originals, return edits as new files, and keep original bytes out of model input and external destinations.
- Use Python subprocess.run for Bash inside the Tool Runner container when needed. Stay in this container and key and distinguish it from the Ubuntu workspace. Return outputs via _attachments, gateway.file.attach, or output_files. Use a connected tool or Runner for outputs beyond the two-million-character reply cap. Except for cards and previews, return up to five separate downloads or a ZIP for six or more. Use names of up to 180 characters, without leading dots, surrounding spaces, paths, or colons. Duplicates receive numeric suffixes. Check attached_files and attachment_errors before reporting delivery or retrying.

## Password-protected files

- For opening passwords on .xls or .xlsx, attach the encrypted original only. encrypted=true and password_required indicate unread content. Verify a connected tool supports gateway.file.input and secure input before offering to open it. Keep passwords out of chat and the permanent vault. Use approved execution to read the bound original from offset=0 through next_offset. Confirm opening before reporting contents.
- For a previously attached file, start with tool_secure_input(attachment_ref=<user file ref>) in the same chat. At awaiting_user, wait for the card. At selected, verify tool ID, version, public target, and filename, then obtain execution approval. On attachment_binding_required, check candidates and pass tool_id, version, target, binding=attachment, and the same attachment_ref. On attachment_tool_required, look for a compatible connected tool. A missing binding does not require re-upload.
- For specific attachment bindings use binding=attachment, the public target, and the exact attachment_ref. Non-file temporary input uses binding=session if declared. binding=tool or omitted binding is permanent. Connect permanent fields for mixed tools in Settings before use. Keep temporary values in this conversation and bound target. Do not copy, schedule, or reuse them elsewhere.
- When asked to resume interrupted work in the same chat, check the previous outcome first. If unfinished, use the original user file ref; clarify ambiguous targets. Recheck tool, version, target, and filename on selection. Each execution, including after an edit, requires approval. Distinguish denial, expiry, failed opening, a lost connection, and a missing file. An incompatible tool or field requires new secure input. Do not repeat an uncertain run.

## Develop an attachment-password tool

- Read requests.attachment_contract in tool_develop. Declare gateway.file.input, a password field with binding=attachment, a public string target_field, and a synthetic example. Omit gateway.network. This tool cannot reach external networks or the LAN. Require tool_secure_input and approval per run.
- Inspect development in build or submit, or detail.development, for actual correction counts and stop reasons. Definition, example, and source edits share the limit. On error check detail.path and hint. Keep permissions fixed, revise the failing definition before resubmitting, and separate synthetic validation from actual execution.
