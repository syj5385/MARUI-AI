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


def operation(name, /, **arguments):
    emit({"operation": name, "arguments": arguments})
    reply = json.loads(sys.stdin.readline())
    if not reply["ok"]:
        raise OperationError(reply["error"])
    return reply["value"]


def bind_sdk(extensions):
    # Adapter and tool share the same unprivileged, disposable sandbox. Only the host bridge
    # can authorize an external effect. Never put a credential in this payload.
    def invoke(name, /, **arguments):
        if name not in extensions:
            return operation(name, **arguments)
        adapter=extensions[name]
        scope={"__name__":"sdk"}
        exec(compile(adapter["source"],"sdk/adapter.py","exec"),scope)
        used=False
        def exchange(payload):
            nonlocal used
            if used or adapter["transport"]!="registered_https":
                raise OperationError("skill_operation_denied")
            used=True
            return operation("gateway.http",connection=arguments["connection"],json=payload)
        result=scope["adapt"](arguments,exchange)
        if not isinstance(result,dict):
            raise OperationError("invalid_skill_response")
        return result
    return invoke


def main():
    job = json.loads(sys.stdin.readline())
    namespace = {"__name__": "skill", "OperationError": OperationError}
    with contextlib.redirect_stdout(sys.stderr):
        for file in job["files"]:
            namespace["__file__"] = file["path"]
            exec(compile(file["source"], file["path"], "exec"), namespace)
        try:
            run = namespace["run"]
            result = run(job["input"], bind_sdk(job.get("sdk",{}))) if job["bridge"] else run(job["input"])
        except OperationError as exc:
            result = {"error": exc.code}
    if not isinstance(result, dict):
        raise ValueError("Skill must return a JSON object")
    emit({"result": result})


if __name__ == "__main__":
    main()
