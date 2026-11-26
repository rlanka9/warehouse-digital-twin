from collections import deque
from warehouse_sim.engine.core import Environment, Event, Resource
from warehouse_sim.kpi.events import EventStore
from warehouse_sim.dispatch.strategies import get_dispatch
from warehouse_sim.process.picking import pick_service_seconds

class PythonWarehouseSimulation:
    """Authoritative headless DES vertical slice.

    Owns clock, task release/queue, dispatch, persistent picker+forklift bundles,
    aisle capacity locks, travel, pick dwell, pack drop, events and KPIs.
    Browser/UI is intentionally absent from this module.
    """
    def __init__(self, resources, router, dispatch="fifo", pack_location="PACK", picker_home="PICKERS"):
        self.env=Environment(); self.resources=list(resources); self.router=router
        self.dispatch=get_dispatch(dispatch); self.pack_location=pack_location; self.picker_home=picker_home
        self.events=EventStore(); self.queue=[]; self.waiters=[]; self.tasks={}; self.aisles={}; self.closed=False

    def emit(self, typ, resource=None, task=None, location=None, details=None):
        return self.events.emit(self.env.now, typ,
            resource_id=getattr(resource,"id",None), task_id=getattr(task,"id",None),
            delivery_id=getattr(task,"delivery_id",None), location=location, details=details)

    def _aisle(self,name):
        if name not in self.aisles:self.aisles[name]=Resource(self.env,1,f"AISLE::{name}")
        return self.aisles[name]

    def _wake(self):
        while self.waiters and (self.queue or self.closed):
            e=self.waiters.pop(0)
            if not e.triggered:e.succeed(True)

    def _wait_work(self):
        e=Event(self.env)
        if self.queue or self.closed:e.succeed(True)
        else:self.waiters.append(e)
        return e

    def _travel_points(self,r,to,task,points):
        distance=self.router.path_distance(points) if hasattr(self.router,"path_distance") else self.router.distance(r.location,to)
        seconds=distance/max(.01,r.effective_speed_ft_s)
        r.state="TRAVEL"
        self.emit("TRAVEL_START",r,task,r.location,{"to":to,"distance_ft":distance,"duration_sec":seconds,"speed_ft_s":r.effective_speed_ft_s,"route":points})
        yield self.env.timeout(seconds/60); r.location=to; r.distance_ft+=distance; r.busy_minutes+=seconds/60
        self.emit("TRAVEL_END",r,task,to,{"distance_ft":distance})

    def _travel(self,r,to,task):
        yield from self._travel_points(r,to,task,self.router.route(r.location,to))

    def _execute(self,r,t):
        t.state="ASSIGNED"; t.assigned_resource=r.id; t.assigned_at=self.env.now; r.current_task=t.id
        self.emit("TASK_ASSIGNED",r,t,r.location,{"queue_wait_min":self.env.now-t.release_time})
        if hasattr(self.router,"route_to_entry"):
            entry=f"ENTRY::{t.aisle}"
            yield from self._travel_points(r,entry,t,self.router.route_to_entry(r.location,t.location))
            aisle=self._aisle(t.aisle); r.state="WAITING_AISLE"; wait_start=self.env.now
            self.emit("AISLE_REQUEST",r,t,t.aisle)
            req=yield aisle.request()
            self.emit("AISLE_ENTER",r,t,t.aisle,{"wait_min":self.env.now-wait_start})
            yield from self._travel_points(r,t.location,t,self.router.route_entry_to_bin(t.location))
            sec=pick_service_seconds(r,t.location); r.state="PICKING"; self.emit("PICK_START",r,t,t.location,{"duration_sec":sec})
            yield self.env.timeout(sec/60); r.busy_minutes+=sec/60; self.emit("PICK_COMPLETE",r,t,t.location)
            yield from self._travel_points(r,entry,t,self.router.route_bin_to_entry(t.location))
            aisle.release(req); self.emit("AISLE_EXIT",r,t,t.aisle)
            yield from self._travel_points(r,self.pack_location,t,self.router.route_entry_to(t.location,self.pack_location))
        else:
            yield from self._travel(r,t.location,t)
            aisle=self._aisle(t.aisle); r.state="WAITING_AISLE"; wait_start=self.env.now
            self.emit("AISLE_REQUEST",r,t,t.aisle)
            req=yield aisle.request()
            self.emit("AISLE_ENTER",r,t,t.aisle,{"wait_min":self.env.now-wait_start})
            sec=pick_service_seconds(r,t.location); r.state="PICKING"; self.emit("PICK_START",r,t,t.location,{"duration_sec":sec})
            yield self.env.timeout(sec/60); r.busy_minutes+=sec/60; self.emit("PICK_COMPLETE",r,t,t.location)
            aisle.release(req); self.emit("AISLE_EXIT",r,t,t.aisle)
            yield from self._travel(r,self.pack_location,t)
        sec=r.effective_seconds(r.drop_seconds); r.state="DROPPING"; self.emit("DROP_START",r,t,self.pack_location,{"duration_sec":sec})
        yield self.env.timeout(sec/60); r.busy_minutes+=sec/60; self.emit("DROP_COMPLETE",r,t,self.pack_location)
        t.state="COMPLETE"; t.completed_at=self.env.now; r.tasks_completed+=1; r.current_task=None
        self.emit("TASK_COMPLETE",r,t,self.pack_location,{"cycle_min":self.env.now-t.release_time})

    def _worker(self,r):
        while True:
            if not self.queue:
                if self.closed:return
                r.state="IDLE"; start=self.env.now; self.emit("RESOURCE_IDLE",r,location=r.location)
                yield self._wait_work(); r.idle_minutes+=self.env.now-start
            if not self.queue:
                if self.closed:return
                continue
            t=self.dispatch.select(r,self.queue,self.router); self.queue.remove(t)
            yield from self._execute(r,t)
            if not self.queue and not self.closed and r.location!=self.picker_home:
                # Physical return is real travel; a later version can interrupt this on new work.
                yield from self._travel(r,self.picker_home,t)
            r.state="IDLE"

    def _release(self,t):
        yield self.env.timeout(max(0,t.release_time-self.env.now)); t.state="QUEUED"; self.tasks[t.id]=t; self.queue.append(t)
        self.emit("TASK_RELEASED",task=t,location=t.location); self._wake()

    def prepare(self,tasks):
        tasks=list(tasks)
        for r in self.resources:self.env.process(self._worker(r))
        for t in tasks:self.env.process(self._release(t))
        last=max((t.release_time for t in tasks),default=0)
        def closer():
            yield self.env.timeout(max(0,last-self.env.now)); yield self.env.timeout(1e-6); self.closed=True; self._wake(); self.emit("RELEASE_COMPLETE")
        self.env.process(closer())

    def run(self,tasks):
        self.prepare(tasks); self.env.run(); return self.summary()

    def run_until(self,tasks, horizon_min):
        """Run the same authoritative DES to a fixed experiment horizon.

        Unlike ``run()``, this does not drain work after the shift horizon. This is
        the execution mode used by capacity experiments so end backlog is observable.
        """
        self.prepare(tasks)
        self.env.run(until=float(horizon_min))
        return self.summary()

    def summary(self):
        completed=[t for t in self.tasks.values() if t.completed_at is not None]
        return {"simulation_end_min":round(self.env.now,4),"tasks_released":len(self.tasks),"tasks_completed":len(completed),
                "resources":len(self.resources),"total_distance_ft":round(sum(r.distance_ft for r in self.resources),2),
                "event_count":len(self.events.events),"avg_cycle_min":round(sum(t.completed_at-t.release_time for t in completed)/len(completed),4) if completed else 0,
                "worker_summary":[{"id":r.id,"equipment_id":r.equipment_id,"tasks_completed":r.tasks_completed,"distance_ft":round(r.distance_ft,2),"idle_min":round(r.idle_minutes,4),"end_location":r.location} for r in self.resources]}
