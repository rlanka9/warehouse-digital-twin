from __future__ import annotations
from collections import defaultdict, deque
from warehouse_des.core import Event
from .strategies import zone_of


class WarehouseOrchestrator:
    """Central job dispatcher for the warehouse runtime.

    The orchestrator is the *only* component allowed to remove queued jobs from
    the global task pool and assign them to physical resources.  Resource
    executors never self-select work.  Once assigned, ownership remains with the
    resource until the executor reports COMPLETE or FAILED.
    """
    TERMINAL = {"COMPLETE", "FAILED", "CANCELLED"}

    def __init__(self, runtime, pool):
        self.runtime = runtime
        self.env = runtime.env
        self.pool = pool
        self.workers = {}
        self.idle = set()
        self.assignments = defaultdict(deque)
        self.waiters = defaultdict(deque)
        self.job_state = {}
        self.job_owner = {}
        self.exceptions = []
        self.closed = False

    def register_worker(self, worker):
        self.workers[worker.id] = worker
        self.idle.add(worker.id)
        self.runtime.emit("ORCHESTRATOR_RESOURCE_AVAILABLE", worker_id=worker.id,
                          actor_type=worker.worker_type, location=worker.location)

    def release_job(self, task, dispatch=True):
        self.job_state[task.id] = "QUEUED"
        self.runtime.emit("ORCHESTRATOR_JOB_QUEUED", task_id=task.id,
                          order_ids=task.order_ids, priority=task.priority,
                          stops=list(task.stops), queue_depth=len(self.pool.tasks))
        if dispatch:
            self.dispatch()

    def close(self):
        self.closed = True
        self.dispatch()
        if not self.pool.tasks:
            self._wake_closed_waiters()

    def _wake_closed_waiters(self):
        for wid, q in list(self.waiters.items()):
            while q:
                e = q.popleft()
                if not e.triggered:
                    e.succeed(None)

    def wait_for_assignment(self, worker):
        q = self.assignments[worker.id]
        e = Event(self.env)
        if q:
            e.succeed(q.popleft())
        elif self.closed and not self.pool.tasks:
            e.succeed(None)
        else:
            self.waiters[worker.id].append(e)
        return e

    def _distance(self, worker, task):
        if not task.stops:
            return float("inf")
        stop = task.stops[0]
        if self.runtime.network:
            try:
                return float(self.runtime.network.distance(worker.location, stop, worker.worker_type))
            except Exception:
                if self.runtime.physical_mode == "strict":
                    raise
        # Deterministic fallback: same zone is preferred when no graph distance exists.
        return 0.0 if zone_of(worker.location) == zone_of(stop) else 1.0

    def _pair_score(self, worker, task):
        mode = str((self.runtime.cfg.get("dispatch", {}) or {}).get("mode", "fifo")).lower()
        if mode == "priority":
            return (task.priority, task.created_at, task.id, worker.id)
        if mode == "same_zone":
            same = 0 if (task.stops and zone_of(worker.location) == zone_of(task.stops[0])) else 1
            return (same, task.priority, task.created_at, task.id, worker.id)
        if mode in ("nearest", "graph_nearest"):
            return (self._distance(worker, task), task.priority, task.created_at, task.id, worker.id)
        # FIFO preserves historical release ordering; resource id is a stable tie-breaker.
        return (task.created_at, task.id, worker.id)

    def dispatch(self):
        """Assign as many queued jobs as possible to currently available resources."""
        while self.pool.tasks and self.idle:
            candidates = []
            for wid in sorted(self.idle):
                worker = self.workers.get(wid)
                if worker is None or not worker.available:
                    continue
                for task in self.pool.tasks:
                    candidates.append((self._pair_score(worker, task), worker, task))
            if not candidates:
                break
            _, worker, task = min(candidates, key=lambda x: x[0])
            self.pool.tasks.remove(task)
            self.idle.discard(worker.id)
            worker.available = False
            worker.current_job_id = task.id
            worker.execution_state = "ASSIGNED"
            self.job_state[task.id] = "ASSIGNED"
            self.job_owner[task.id] = worker.id
            self.runtime.emit("ORCHESTRATOR_JOB_ASSIGNED", worker_id=worker.id,
                              actor_type=worker.worker_type, task_id=task.id,
                              order_ids=task.order_ids, stops=list(task.stops),
                              queue_depth=len(self.pool.tasks), resource_location=worker.location)
            waitq = self.waiters[worker.id]
            if waitq:
                e = waitq.popleft()
                if not e.triggered:
                    e.succeed(task)
            else:
                self.assignments[worker.id].append(task)
        if self.closed and not self.pool.tasks:
            self._wake_closed_waiters()

    def execution_state(self, worker, task, state, **details):
        worker.execution_state = state
        self.job_state[task.id] = "EXECUTING" if state not in self.TERMINAL else state
        self.runtime.emit("RESOURCE_EXECUTION_STATE", worker_id=worker.id,
                          actor_type=worker.worker_type, task_id=task.id,
                          execution_state=state, job_state=self.job_state[task.id], **details)

    def complete(self, worker, task):
        self.job_state[task.id] = "COMPLETE"
        self.runtime.emit("ORCHESTRATOR_JOB_COMPLETE", worker_id=worker.id,
                          actor_type=worker.worker_type, task_id=task.id,
                          order_ids=task.order_ids, location=worker.location)
        self._release_resource(worker, task)

    def fail(self, worker, task, exc):
        reason = f"{type(exc).__name__}: {exc}"
        self.job_state[task.id] = "FAILED"
        self.exceptions.append({"time_min": self.env.now, "task_id": task.id,
                                "worker_id": worker.id, "reason": reason})
        self.runtime.emit("ORCHESTRATOR_JOB_FAILED", worker_id=worker.id,
                          actor_type=worker.worker_type, task_id=task.id,
                          order_ids=task.order_ids, location=worker.location,
                          reason=reason)
        self._release_resource(worker, task)

    def _release_resource(self, worker, task):
        if self.job_owner.get(task.id) == worker.id:
            self.job_owner.pop(task.id, None)
        worker.current_job_id = None
        worker.execution_state = "IDLE"
        worker.available = True
        self.idle.add(worker.id)
        self.runtime.emit("ORCHESTRATOR_RESOURCE_AVAILABLE", worker_id=worker.id,
                          actor_type=worker.worker_type, location=worker.location,
                          previous_task_id=task.id)
        self.dispatch()

    def snapshot(self):
        queued = sum(1 for s in self.job_state.values() if s == "QUEUED")
        assigned = sum(1 for s in self.job_state.values() if s in ("ASSIGNED", "EXECUTING"))
        complete = sum(1 for s in self.job_state.values() if s == "COMPLETE")
        failed = sum(1 for s in self.job_state.values() if s == "FAILED")
        return {
            "queued": queued, "active": assigned, "complete": complete, "failed": failed,
            "idle_resources": len(self.idle),
            "job_state": dict(self.job_state), "job_owner": dict(self.job_owner),
            "exceptions": list(self.exceptions),
        }
