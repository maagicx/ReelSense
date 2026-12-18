"""Single event-loop admission with round-robin service across waiting callers."""
import asyncio
from collections import Counter, OrderedDict, deque
from contextlib import asynccontextmanager
from contextvars import ContextVar

_pending = ContextVar("pending", default=None)


def track(future):
    pending = _pending.get()
    if pending is not None:
        pending.append(future)
    return future


class Busy(Exception):
    pass


class Admission:
    def __init__(self, active, waiting, per_user):
        if min(active, per_user) < 1 or waiting < 0:
            raise ValueError("Invalid queue limits")
        self.capacity = active
        self.limit = active + waiting
        self.per_user = per_user
        self.counts = Counter()
        self.queue = OrderedDict()
        self.running = 0

    @property
    def waiting(self):
        return max(0, self.counts.total() - self.running)

    def _dispatch(self):
        while self.queue and self.running < self.capacity:
            user, line = self.queue.popitem(last=False)
            ticket = line.popleft()
            if line:
                self.queue[user] = line
            self.running += 1
            ticket.set_result(None)

    def _release(self, user, ticket):
        self.counts[user] -= 1
        if not self.counts[user]:
            del self.counts[user]
        if ticket.done():
            self.running -= 1
        else:
            self.queue[user].remove(ticket)
            if not self.queue[user]:
                del self.queue[user]
        self._dispatch()

    @asynccontextmanager
    async def slot(self, user):
        if self.counts.total() >= self.limit or self.counts[user] >= self.per_user:
            raise Busy
        loop = asyncio.get_running_loop()
        ticket = loop.create_future()
        self.counts[user] += 1
        self.queue.setdefault(user, deque()).append(ticket)
        self._dispatch()
        pending = []
        token = _pending.set(pending)
        try:
            await asyncio.shield(ticket)
            yield
        finally:
            _pending.reset(token)
            # A client may have received a job ID while its worker is still busy.
            if pending and not pending[-1].done():
                pending[-1].add_done_callback(
                    lambda _: loop.call_soon_threadsafe(self._release, user, ticket))
            else:
                self._release(user, ticket)


async def offload(fn, *args):
    """Keep admission until the thread finishes, even after client disconnect."""
    task = track(asyncio.create_task(asyncio.to_thread(fn, *args)))
    return await asyncio.shield(task)
