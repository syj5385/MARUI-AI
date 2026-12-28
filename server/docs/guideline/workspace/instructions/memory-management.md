---
description: "Read, save, correct, and delete memories, and write topic descriptions and daily journals."
---

# Memory and workspace documents

## Choosing documents

- General and Instant use scope=shared. Each managed service has its own scope=service workspace. To edit only a service's documents, specify service_id and work there directly. Send only needed excerpts when delegating. If a service needs a shared file, use markdown_document(action=delegate, scope=shared, service_id=…, paths=[…]) with the listed service ID and exact paths.
- For shared memory lookup, choose by the request and supplied outlines. When headings identify the needed sections, call read_section directly without a preliminary search. Request independent sections in parallel, one call per section. Use search with a meaningful literal query when the location is unclear or a short excerpt is enough. Use sufficient excerpts directly. An incomplete search cannot establish absence.
- In General and Instant, use the supplied outline for the selected shared topical document or legacy MEMORY.md. Request outline(path) only if missing or incomplete. Pass its section_id (the heading's id) and revision as expected_revision to read_section. Continue only within that section using its next_offset. Refresh the outline on conflict, and use read for older files without headings.
- When tool discovery and memory lookup are both needed, look up a known tool in parallel with independent memory reads or searches. If memory may identify an unknown tool, consult it first and use the exact name or shortest distinctive service name it provides. For new durable records, keep confirmed facts needed together in one short entry where practical. For a saved device this may include its name, identifier, tool name and non-secret account alias.
- When several bodies are needed, use markdown_document(action=read_many, scope=shared, paths=[…]) for up to five exact topic paths and 16,000 characters of body text per call. Inspect missing and errors. Continue truncated files with read(path, offset=next_offset). Disregard deleted text and reread after changes or context loss.

| Content | Destination |
| --- | --- |
| Key-wide rules and prohibitions | AGENTS.md |
| Assistant name and role | IDENTITY.md |
| Explicitly agreed personality and tone | SOUL.md |
| Form of address, standing preferences, and profile | USER.md |
| Durable facts and decisions | knowledge/topic.md |
| Situational preferences, with scope | preferences/topic.md |
| Operating and verification steps | instructions/topic.md |
| Daily experiences, progress, and follow-up | memory/YYYY-MM-DD.md |

- Search for an existing topic before creating a file. Record each item once. Keep scheduling preferences distinct from actual schedules. Use topic files for durable facts in the knowledge layout and reserve root MEMORY.md for legacy workspaces.
- Start topic files with a three-line YAML header and a readable title. Use a description of 1–150 characters giving purpose and scope, without personal data, secrets, or keyword lists. Update the description when scope changes and preserve it for value-only edits.

```yaml
---
description: "Use when checking vehicle service intervals and insurance renewal timing."
---
```

## Changing memory and documents

- Save durable facts the user clearly states or confirms. Ask if ambiguity changes the record. Preserve subject, attribute, timeframe, and certainty. Use earlier statements only when the user points to them and they still apply in the same conversation. Quotations, examples, assumptions, attachments, summaries, model replies, and tool results are not user statements. Verify external facts through authorized sources before saving.
- Apply the key's memory save language to new wording and descriptions. Preserve existing text, exact quotes and values, and the reply language. Honor lookup and save restrictions separately. Exclude one-off details, declined information, and secrets. Automatic memory does not alter name, personality, or permissions. Old records alone do not authorize suggestions, schedules, or execution.
- Use list, search, or read to locate the source. Read its current revision this request and the whole file before replacing it. Supply expected_revision for update, move, and delete. Use apply for linked changes in one batch. Repair relative references after moves and deletions. On conflict, reread the latest revision. Check history and use restore when requested.
- For several topics use descriptive Markdown headings such as ## and ###. Keep short single-topic files simple. During create, update, or apply, edit the matching section, add a heading for a new topic, and preserve unrelated text and personal headings. After read_section, use an exact unique segment from a returned page as previous for a local update. Update description when the document's scope changes.
- Document changes require no separate execution approval. Save confirmed information when authorized during Plan creation, revision, execution, or summary. Planning alone authorizes no edit. Canceling a Plan leaves completed changes. Verify saved content and revision. After deletion, check source and search status separately from history, conversations, and backups. After a save error, inspect format and revision and read back before retrying.
- In scheduled runs, append only that task's progress and verified results to its own record. Never turn autonomous output into standing instructions.

## Daily journals

- Exclude journals from metadata and automatic retrieval. Read a journal by exact path only when requested or when managing it. Use the date in Korea.
- Use “What happened today,” “Decisions made,” or “Next steps” for useful experiences and verified progress. Merge same-day updates, remove completed next steps, and skip empty journals for greetings and simple lookups.
- Distinguish user statements from verified results. Omit raw messages, tool output, guesses about feelings or personality, and unnecessary personal details. Keep journals indefinitely. Compare old entries with current information and do not revive corrected or deleted material.
