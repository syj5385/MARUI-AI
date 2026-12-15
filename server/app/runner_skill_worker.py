"""Executed by Python inside the key's runner. stdin/stdout carry the skill bridge."""
import contextlib
import json
import sys


class OperationError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


wire = sys.stdout


def emit(frame):
    print(json.dumps(frame, allow_nan=False), file=wire, flush=True)


def operation(name, **arguments):
    emit({"operation": name, "arguments": arguments})
    reply = json.loads(sys.stdin.readline())
    if not reply["ok"]:
        raise OperationError(reply["error"])
    return reply["value"]


def main():
    job = json.loads(sys.stdin.readline())
    namespace = {"__name__": "skill", "OperationError": OperationError}
    with contextlib.redirect_stdout(sys.stderr):
        for file in job["files"]:
            namespace["__file__"] = file["path"]
            exec(compile(file["source"], file["path"], "exec"), namespace)
        try:
            run = namespace["run"]
            result = run(job["input"], operation) if job["bridge"] else run(job["input"])
        except OperationError as exc:
            result = {"error": exc.code}
    if not isinstance(result, dict):
        raise ValueError("Skill must return a JSON object")
    emit({"result": result})


if __name__ == "__main__":
    main()
