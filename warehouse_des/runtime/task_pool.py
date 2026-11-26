from __future__ import annotations
from collections import deque
from warehouse_des.core import Event

class TaskPool:
    def __init__(self, env):
        self.env = env
        self.tasks = []
        self.waiters = deque()
        self.closed = False

    def put(self, task):
        self.tasks.append(task)
        self._wake(max_count=1)

    def close(self):
        self.closed = True
        self._wake(max_count=None)

    def _wake(self, max_count=None):
        available = len(self.tasks) if not self.closed else len(self.waiters)
        if max_count is not None:
            available = min(available, int(max_count))
        woke = 0
        while self.waiters and (self.tasks or self.closed) and woke < available:
            e = self.waiters.popleft()
            if not e.triggered:
                e.succeed(True); woke += 1

    def wait_for_work(self):
        e = Event(self.env)
        if self.tasks or self.closed:
            e.succeed(True)
        else:
            self.waiters.append(e)
        return e

    def pop(self, selector, worker):
        if not self.tasks:
            return None
        task = selector(self.tasks, worker)
        if task is None:
            return None
        self.tasks.remove(task)
        return task
