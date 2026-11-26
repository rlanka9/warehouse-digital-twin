from warehouse_des.runtime import (
    WarehouseOrder, ConcurrentWarehouseRuntime, SpatialCongestion,
    task_generation, choose_task, WorkerState
)
from fastapi.testclient import TestClient
from studio.app import app

client = TestClient(app)

def base_cfg():
    return {
        "name":"Concurrent Test","seed":1,
        "resources":{"picker":{"capacity":3},"pick_cart":{"capacity":3}},
        "release":{"mode":"continuous","wave_interval_minutes":60},
        "task_generation":{"mode":"discrete_order","batch_size":2},
        "dispatch":{"mode":"fifo"},
        "picking":{"start_location":"DISPATCH","return_to":"STAGE","pick_seconds_per_stop":1},
        "travel":{"picker_speed_ft_per_sec":4,"default_leg_ft":40},
        "congestion":{"enabled":True,"aisle_capacity":1,"per_extra_multiplier":.5,"max_multiplier":2.5},
        "cost":{"picker_labor_per_hour":30,"pick_cart_per_hour":2},
    }

def test_health_050():
    r=client.get("/api/health")
    assert r.status_code==200
    assert r.json()["version"]=="0.9.0"

def test_task_generation_modes():
    orders=[
        WarehouseOrder("O1",0,["W0101","P0101"]),
        WarehouseOrder("O2",0,["W0102","R0101"])
    ]
    assert len(task_generation(orders,"discrete_order"))==2
    assert len(task_generation(orders,"line"))==4
    assert len(task_generation(orders,"zone"))==4
    assert len(task_generation(orders,"batch",2))==1

def test_nearest_dispatch_uses_worker_location():
    orders=[
        WarehouseOrder("O1",0,["W0101"]),
        WarehouseOrder("O2",0,["P0101"])
    ]
    tasks=task_generation(orders,"discrete_order")
    w=WorkerState("P1",location="W0199")
    assert choose_task(tasks,w,"nearest").order_ids==["O1"]

def test_wave_and_multiple_workers_complete():
    cfg=base_cfg()
    cfg["release"]={"mode":"wave","wave_interval_minutes":30,"first_wave_minute":0}
    orders=[
        WarehouseOrder(f"O{i}", i*2, ["W0101","W0102"])
        for i in range(1,10)
    ]
    rt=ConcurrentWarehouseRuntime(cfg)
    s=rt.run(orders)
    assert s["orders_completed"]==9
    assert s["tasks_completed"]==9
    assert s["pickers"]==3
    assert any(x["event"]=="TASK_ASSIGNED" for x in rt.log)
    assert len({x["worker_id"] for x in rt.log if x["event"]=="TASK_ASSIGNED"}) >= 2

def test_aisle_congestion_tracks_peak():
    c=SpatialCongestion({"enabled":True,"aisle_capacity":1,"per_extra_multiplier":.5})
    a1=c.enter("W060508","picker")
    a2=c.enter("W060509","picker")
    assert a1==a2=="W06"
    mult,_=c.multiplier("W06","picker")
    assert mult>1
    assert c.peak["W06"]==2

def test_runtime_api():
    cfg=base_cfg()
    cfg["demand"]={"orders":12,"release_window_minutes":10,"stops":["W0101","W0102","P0101"],"stops_per_order":2}
    r=client.post("/api/runtime/run",json={"scenario":cfg})
    assert r.status_code==200, r.text
    x=r.json()
    assert x["orders_completed"]==12
    assert x["tasks_completed"]==12
    assert "peak_aisle_occupancy" in x
