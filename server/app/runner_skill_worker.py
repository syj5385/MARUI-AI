"""Executed by Python inside the key's runner. stdin/stdout carry the skill bridge."""
import contextlib
import json
import sys

# Direct jobs use -S and wheel jobs use an isolated venv. Keep both on the same
# image-provided decoder, independent of user packages and without running .pth files.
sys.path.insert(0, "/opt/marui-media")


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


def bind_sdk(extensions, credentials=None):
    # Direct adapters share the tool's socket access. Never put a credential in this payload.
    live = globals().get("DIRECT", False)
    def invoke(name, /, **arguments):
        if name == "gateway.secret":
            field=arguments.get("field")
            if not live or not credentials or field not in credentials:
                raise OperationError("credential_required")
            return {"value":credentials[field]}
        if name == "gateway.network" and not arguments:
            return {"live": live}
        if name not in extensions:
            return operation(name, **arguments)
        adapter=extensions[name]
        scope={"__name__":"sdk"}
        exec(compile(adapter["source"],"sdk/adapter.py","exec"),scope)
        if adapter["transport"] not in ("none","direct"):
            raise OperationError("skill_operation_denied")
        def exchange(payload):
            raise OperationError("skill_operation_denied")
        if adapter["transport"] == "direct" and not live:
            raise OperationError("skill_operation_denied")
        result=scope["adapt"](arguments,None if adapter["transport"] == "direct" else exchange)
        if not isinstance(result,dict):
            raise OperationError("invalid_skill_response")
        return result
    return invoke


def main():
    job = json.loads(sys.stdin.readline())
    private = json.loads(sys.stdin.readline()) if job.get("private_input") and globals().get("DIRECT", False) else {}
    namespace = {"__name__": "skill", "OperationError": OperationError}
    with contextlib.redirect_stdout(sys.stderr):
        for file in job["files"]:
            namespace["__file__"] = file["path"]
            exec(compile(file["source"], file["path"], "exec"), namespace)
        try:
            run = namespace["run"]
            result = run(job["input"], bind_sdk(job.get("sdk",{}),private)) if job["bridge"] else run(job["input"])
        except OperationError as exc:
            result = {"error": exc.code}
    if not isinstance(result, dict):
        raise ValueError("Skill must return a JSON object")
    emit({"result": result})


if __name__ == "__main__":
    main()
