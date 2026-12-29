"""Lend execution capacity without detaching the user's turn or its session."""
import asyncio
from contextlib import asynccontextmanager
from time import monotonic

MAX_PARKED_TURNS = 16


class ApprovalSlots:
    def __init__(self, wake):
        self.wake = wake
        self.handlers = {}
        self.parked = {}
        self.ready = {}  # FIFO by decision, not by the age of the prompt.

    @asynccontextmanager
    async def handler(self, tid):
        # A parallel tool arriving while suspended cannot use the lent slot.
        while tid in self.parked:
            await self.parked[tid].wait()
        active = self.handlers.setdefault(tid, set())
        task = asyncio.current_task()
        active.add(task)
        try:
            yield
        finally:
            active.discard(task)
            if not active:
                self.handlers.pop(tid, None)

    def park(self, tid):
        # Never release capacity on behalf of another running tool. Bound the
        # number of retained provider connections independently of active work.
        if (self.handlers.get(tid) != {asyncio.current_task()} or
                tid in self.parked or len(self.parked) >= MAX_PARKED_TURNS):
            return None
        gate = self.parked[tid] = asyncio.Event()
        self.wake.set()
        return gate

    def clear(self, tid):
        self.ready.pop(tid, None)
        if gate := self.parked.pop(tid, None):
            gate.set()
            self.wake.set()

    def available(self, running, limit):
        """Reserve released slots for decided turns before admitting any new work."""
        free = limit - len(running - self.parked.keys())
        for tid in list(self.ready):
            if free <= 0:
                break
            if tid in running:
                self.clear(tid)
                free -= 1
        return free

    async def resume(self, turn, gate, signal):
        tid = turn["turn_id"]
        if self.parked.get(tid) is not gate:
            return False
        started = monotonic()
        self.ready[tid] = True
        self.wake.set()
        stopped = asyncio.create_task(signal.wait())
        granted = asyncio.create_task(gate.wait())
        try:
            await asyncio.wait((stopped, granted), return_when=asyncio.FIRST_COMPLETED)
            return gate.is_set() and not signal.is_set()
        finally:
            stopped.cancel()
            granted.cancel()
            turn["approval_resume_ms"] = turn.get("approval_resume_ms", 0) + (monotonic() - started) * 1000
