---
name: terminal
description: Build and test projects in the connected Ubuntu workspace, run standalone Python or C programs, and attach results.
---
# Terminal

Choose the available runtime for this key. Use `ubuntu_runner_shell` for existing projects, multiple files or installed packages. Inspect prior edits under `/workspace/projects/<project>` before changing anything. Ubuntu runs as root inside a key-specific guest. Verify with `id -u` when needed. Preserve shared files and packages. Never access the host or another key.

Use `terminal_run_code` only when available for a standalone `python` or `c` source (8,000 characters), optional stdin (1,000 characters) and up to four outputs. Request files in the same call because this container is temporary.

```json
{"language":"python","source":"print(int(input()) * 2)","stdin":"21"}
```

Expect 42. Build or test changes and check exit_code or run.exit_code, stdout and stderr. Distinguish compile and runtime errors. Stop on denial or missing access.

To attach an existing Ubuntu file with `ubuntu_runner_shell`, omit script and pass output_files with paths to regular files in /workspace. Use names up to 180 characters without leading dots. Verify attached_files and any renamed duplicates. Report attachment_errors and preview_errors without repeating the original job. Six or more downloads may be zipped.

```json
{"output_files":["/workspace/projects/demo/report.csv"]}
```

The standalone [execution script](scripts/run_code.py) delegates to Gateway's `terminal.run`.
