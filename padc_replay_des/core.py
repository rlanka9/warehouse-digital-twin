from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass
from typing import Any, Callable, Generator, Optional


class Event:
    def __init__(self, env: "Environment"):
        self.env = env
        self.triggered = False
        self.value: Any = None
        self.callbacks: list[Callable[["Event"], None]] = []

    def succeed(self, value: Any = None) -> "Event":
        if self.triggered:
            raise RuntimeError("Event already triggered")
        self.triggered = True
        self.value = value
        callbacks = list(self.callbacks)
        self.callbacks.clear()
        for cb in callbacks:
            self.env._schedule_callback(self.env.now, cb, self)
        return self

    def add_callback(self, cb: Callable[["Event"], None]) -> None:
        if self.triggered:
            self.env._schedule_callback(self.env.now, cb, self)
        else:
            self.callbacks.append(cb)


class Timeout(Event):
    def __init__(self, env: "Environment", delay: float, value: Any = None):
        super().__init__(env)
        if delay < 0:
            raise ValueError("delay must be >= 0")
        env._schedule_callback(env.now + delay, lambda _ev: self.succeed(value), self)


class Process(Event):
    def __init__(self, env: "Environment", generator: Generator):
        super().__init__(env)
        self.generator = generator
        env._schedule_callback(env.now, self._resume, None)

    def _resume(self, event: Optional[Event]) -> None:
        try:
            yielded = next(self.generator) if event is None else self.generator.send(event.value)
        except StopIteration as stop:
            self.succeed(getattr(stop, "value", None))
            return
        if not isinstance(yielded, Event):
            raise TypeError(f"Processes must yield Event objects, got {type(yielded)!r}")
        yielded.add_callback(self._resume)


class Environment:
    def __init__(self):
        self.now = 0.0
        self._queue: list[tuple[float, int, Callable[[Optional[Event]], None], Optional[Event]]] = []
        self._counter = itertools.count()

    def _schedule_callback(self, when: float, callback: Callable[[Optional[Event]], None], event: Optional[Event]) -> None:
        heapq.heappush(self._queue, (float(when), next(self._counter), callback, event))

    def timeout(self, delay: float, value: Any = None) -> Timeout:
        return Timeout(self, delay, value)

    def process(self, generator: Generator) -> Process:
        return Process(self, generator)

    def run(self, until: Optional[float] = None) -> None:
        while self._queue:
            when, seq, callback, event = heapq.heappop(self._queue)
            if until is not None and when > until:
                heapq.heappush(self._queue, (when, seq, callback, event))
                self.now = float(until)
                return
            self.now = when
            callback(event)


@dataclass
class ResourceSnapshot:
    time: float
    in_use: int
    queue_length: int


class Request(Event):
    def __init__(self, resource: "Resource"):
        super().__init__(resource.env)
        self.resource = resource
        self.requested_at = resource.env.now
        self.granted_at: Optional[float] = None
        self.released = False


class Resource:
    def __init__(self, env: Environment, capacity: int, name: str):
        if capacity <= 0:
            raise ValueError("capacity must be > 0")
        self.env = env
        self.capacity = int(capacity)
        self.name = name
        self.users: list[Request] = []
        self.queue: list[Request] = []
        self.snapshots: list[ResourceSnapshot] = [ResourceSnapshot(env.now, 0, 0)]

    def request(self) -> Request:
        req = Request(self)
        if len(self.users) < self.capacity:
            self._grant(req)
        else:
            self.queue.append(req)
            self._snapshot()
        return req

    def _grant(self, req: Request) -> None:
        self.users.append(req)
        req.granted_at = self.env.now
        self._snapshot()
        req.succeed(req)

    def release(self, req: Request) -> None:
        if req.released:
            return
        req.released = True
        if req in self.users:
            self.users.remove(req)
        if self.queue and len(self.users) < self.capacity:
            nxt = self.queue.pop(0)
            self._grant(nxt)
        else:
            self._snapshot()

    def _snapshot(self) -> None:
        state = ResourceSnapshot(self.env.now, len(self.users), len(self.queue))
        if self.snapshots and self.snapshots[-1].time == state.time:
            self.snapshots[-1] = state
        else:
            self.snapshots.append(state)

    def utilization(self, end_time: float) -> float:
        if end_time <= 0:
            return 0.0
        snaps = self.snapshots + [ResourceSnapshot(end_time, len(self.users), len(self.queue))]
        busy_area = 0.0
        for a, b in zip(snaps, snaps[1:]):
            dt = max(0.0, b.time - a.time)
            busy_area += a.in_use * dt
        return busy_area / (self.capacity * end_time)
