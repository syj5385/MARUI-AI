"""Stream normal text without exposing structured plans or questions."""
import json


class ResponseStream:
    """Hold a potential machine marker while letting ordinary text stream."""

    def __init__(self, turn, *, markers=(), batch_prefix=None):
        self.markers = markers
        self.batch_prefix = batch_prefix
        self.plan_prefix = '{"execution_plan"' if turn.get("plan_mode") is not None else None
        self.plan_header = (self.plan_prefix + ":" + json.dumps(turn["turn_id"])) if self.plan_prefix else None
        self.question_prefix = '{"gateway_clarification"'
        self.question_matched = False
        self.batch_matched = False
        self.pending = ""

    def accept(self, delta):
        if not self.plan_header or "\n" not in delta:
            return self._accept(delta)
        visible = []
        for index, line in enumerate(delta.split("\n")):
            if index:
                visible.append(self._accept("\n"))
                self.plan_prefix = self.plan_header
            visible.append(self._accept(line))
        return "".join(visible)

    def _accept(self, delta):
        if self.question_matched or self.batch_matched:
            return ""
        if not self.markers and not self.batch_prefix and not self.plan_prefix and not self.question_prefix:
            return delta
        self.pending += delta
        prefix = "".join(self.pending.split())
        if self.question_prefix:
            if prefix.startswith(self.question_prefix):
                self.question_matched = True
                self.pending = ""
                return ""
            if len(self.pending) < 96 and self.question_prefix.startswith(prefix):
                return ""
            self.question_prefix = None
        if self.plan_prefix:
            if prefix.startswith(self.plan_prefix):
                self.batch_matched = True
                self.pending = ""
                return ""
            if len(self.pending) < 96 and self.plan_prefix.startswith(prefix):
                return ""
            self.plan_prefix = None
        if self.batch_prefix:
            if prefix.startswith(self.batch_prefix):
                self.pending = ""
                self.batch_matched = True
                return ""
            if len(self.pending) < 96 and self.batch_prefix.startswith(prefix):
                return ""
        if len(self.pending) < 512 and any(marker.startswith(prefix) for marker in self.markers):
            return ""
        visible = self.pending
        self.pending, self.markers = "", ()
        self.batch_prefix = None
        return visible
