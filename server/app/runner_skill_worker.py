"""Executed by Python inside the key's runner. stdin/stdout carry the skill bridge."""
import contextlib
import json
import sys

# Direct jobs use -S and wheel jobs use an isolated venv. Keep both on the same
# image-provided decoder, independent of user packages and without running .pth files.
sys.path.insert(0, "/opt/marui-media")
sys.path.insert(0, "/opt/packages/lib/python%d.%d/site-packages"%sys.version_info[:2])


class OperationError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


wire = sys.stdout


def emit(frame):
    print(json.dumps(frame, allow_nan=False), file=wire, flush=True)


def operation(name, /, **arguments):
    emit({"operation": name, "arguments": arguments})
    reply = json.loads(sys.stdin.readline())
    if not reply["ok"]:
        raise OperationError(reply["error"])
    return reply["value"]


def bind_sdk(credentials=None):
    live = globals().get("DIRECT", False)
    def invoke(name, /, **arguments):
        if name == "gateway.secret":
            field=arguments.get("field")
            if not credentials or field not in credentials:
                raise OperationError("credential_required")
            return {"value":credentials[field]}
        if name == "gateway.network" and not arguments:
            return {"live": live}
        return operation(name, **arguments)
    return invoke


def main():
    job = json.loads(sys.stdin.readline())
    private = json.loads(sys.stdin.readline()) if job.get("private_input") and (globals().get("DIRECT", False) or globals().get("LOCAL_PRIVATE", False)) else {}
    namespace = {"__name__": "skill", "OperationError": OperationError}
    with contextlib.redirect_stdout(sys.stderr):
        for file in job["files"]:
            namespace["__file__"] = file["path"]
            exec(compile(file["source"], file["path"], "exec"), namespace)
        try:
            run = namespace["run"]
            result = run(job["input"], bind_sdk(private)) if job["bridge"] else run(job["input"])
        except OperationError as exc:
            result = {"error": exc.code}
    if not isinstance(result, dict):
        raise ValueError("Skill must return a JSON object")
    emit({"result": result})


if __name__ == "__main__":
    main()
