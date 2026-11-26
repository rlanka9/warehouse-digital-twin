from warehouse_des.core import Environment, Resource
from warehouse_des.physical.network import WarehouseNetwork
from warehouse_des.runtime.task_pool import TaskPool


def tiny_network():
    return WarehouseNetwork.from_dict({
        "nodes":[{"id":"A"},{"id":"B"},{"id":"C"}],
        "edges":[
            {"id":"AB","a":"A","b":"B","distance_ft":10},
            {"id":"BC","a":"B","b":"C","distance_ft":10},
        ],
    })


def test_static_shortest_path_is_cached():
    n=tiny_network()
    assert n.distance("A","C","picker")==20
    assert n.path_cache_misses==1 and n.path_cache_hits==0
    assert n.distance("A","C","picker")==20
    assert n.path_cache_misses==1 and n.path_cache_hits==1


def test_dynamic_path_bypasses_cache():
    n=tiny_network()
    n.shortest_path("A","C","picker", penalty=lambda eid,e:0)
    assert n.path_cache_misses==0 and n.path_cache_hits==0


def test_resource_busy_time_is_request_local_with_capacity_two():
    env=Environment(); r=Resource(env,2,"R")
    seen=[]
    def p1():
        req=yield r.request(); yield env.timeout(2); r.release(req); seen.append("p1")
    def p2():
        req=yield r.request(); yield env.timeout(5); r.release(req); seen.append("p2")
    env.process(p1()); env.process(p2()); env.run()
    assert seen==["p1","p2"]
    assert abs(r.busy_time-7.0)<1e-9


def test_task_pool_wakes_only_one_waiter_per_new_task():
    env=Environment(); pool=TaskPool(env)
    a=pool.wait_for_work(); b=pool.wait_for_work(); c=pool.wait_for_work()
    pool.put(object())
    env.run()
    assert sum(int(x.triggered) for x in (a,b,c))==1
