"""Admission for fixed controller slots. Caller holds Pool.lock until reservation."""
from dataclasses import dataclass
from app.tool_controller import CAP, MEMORY

MiB = 1024**2

@dataclass(frozen=True)
class Limits:
    memory: int
    disk: int

TOOL = Limits(MEMORY, 64 * MiB)
DEVELOPMENT = Limits(1024 * MiB, 1024 * MiB)


def free_slot(prefix, live, reserved, new, *, memory, available, disk):
    """Reserve mode from the controller only. Refuse ambiguous or untracked Docker state."""
    if new not in (TOOL, DEVELOPMENT) or not live.issubset(reserved):
        return None
    if len(reserved) >= CAP or (new == DEVELOPMENT and DEVELOPMENT in reserved.values()):
        return None
    profiles = [*reserved.values(), new]
    if any(p not in (TOOL, DEVELOPMENT) for p in profiles):
        return None
    if memory < sum(p.memory for p in profiles) + 256 * MiB:
        return None
    if available < new.memory + 128 * MiB or disk < sum(p.disk for p in profiles):
        return None
    return next((prefix + str(i) for i in range(CAP) if prefix + str(i) not in reserved), None)
