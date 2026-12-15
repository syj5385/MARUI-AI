"""Run one source file through the Gateway's approved code executor."""


def run(job, operation):
    return operation("terminal.run", **job["arguments"])
