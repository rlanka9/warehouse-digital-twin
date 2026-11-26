from warehouse_sim.domain.models import PickTask, PickingResource
from warehouse_sim.routing.router import DistanceRouter
from warehouse_sim.runtime.simulation import PythonWarehouseSimulation

def make(resources=1):
    rs=[PickingResource(f"P{i+1:02d}",f"FL{i+1:02d}") for i in range(resources)]
    router=DistanceRouter({"PICKERS->W074505":100,"W074505->PACK":100,"PACK->PICKERS":50,"PICKERS->W074506":100,"W074506->PACK":100})
    return PythonWarehouseSimulation(rs,router)

def test_vertical_slice_completes_and_is_auditable():
    s=make(); out=s.run([PickTask("T1","D1","W074505","W07")])
    assert out["tasks_completed"]==1
    types=[e.event_type for e in s.events.events]
    for x in ["TASK_RELEASED","TASK_ASSIGNED","AISLE_REQUEST","AISLE_ENTER","PICK_START","PICK_COMPLETE","AISLE_EXIT","DROP_START","TASK_COMPLETE"]: assert x in types

def test_aisle_is_capacity_one():
    s=make(2); s.run([PickTask("T1","D1","W074505","W07"),PickTask("T2","D2","W074506","W07")])
    enters=[e for e in s.events.events if e.event_type=="AISLE_ENTER"]
    exits=[e for e in s.events.events if e.event_type=="AISLE_EXIT"]
    assert len(enters)==2 and len(exits)==2
    assert enters[1].time_min >= exits[0].time_min

def test_efficiency_changes_physical_duration():
    fast=PickingResource("P01","FL01",efficiency=1.0); slow=PickingResource("P01","FL01",efficiency=.5)
    r=DistanceRouter({"PICKERS->W074505":100,"W074505->PACK":100})
    a=PythonWarehouseSimulation([fast],r).run([PickTask("T1","D1","W074505","W07")])
    b=PythonWarehouseSimulation([slow],r).run([PickTask("T1","D1","W074505","W07")])
    assert b["simulation_end_min"] > a["simulation_end_min"]
