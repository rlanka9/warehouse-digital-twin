from warehouse_des.physical import WarehouseNetwork
from warehouse_des.runtime import WarehouseOrder,ConcurrentWarehouseRuntime
from fastapi.testclient import TestClient
from studio.app import app
client=TestClient(app)
N={"nodes":[{"id":"DISPATCH"},{"id":"I","capacity":1},{"id":"A"},{"id":"B"},{"id":"STAGE"}],"edges":[{"id":"e1","a":"DISPATCH","b":"I","distance_ft":40,"capacity":1},{"id":"e2","a":"I","b":"A","distance_ft":40,"capacity":1},{"id":"e3","a":"I","b":"B","distance_ft":40,"capacity":1},{"id":"e4","a":"A","b":"STAGE","distance_ft":80},{"id":"e5","a":"B","b":"STAGE","distance_ft":80}]}
def test_health(): assert client.get("/api/health").json()["version"]=="0.9.0"
def test_route():
 n=WarehouseNetwork.from_dict(N);_,e,d=n.shortest_path("DISPATCH","A");assert e==["e1","e2"] and d==80
def test_blocking():
 c={"resources":{"picker":{"capacity":2}},"release":{"mode":"wave","wave_interval_minutes":60,"first_wave_minute":0},"task_generation":{"mode":"discrete_order"},"dispatch":{"mode":"fifo"},"picking":{"start_location":"DISPATCH","return_to":"STAGE","pick_seconds_per_stop":1},"travel":{"picker_speed_ft_per_sec":4},"physical_network":N,"traffic":{},"cost":{}}
 rt=ConcurrentWarehouseRuntime(c);s=rt.run([WarehouseOrder("1",0,["A"]),WarehouseOrder("2",0,["B"])])
 assert s["orders_completed"]==2 and s["physical_network_enabled"] and s["traffic_conflicts"]>=1
