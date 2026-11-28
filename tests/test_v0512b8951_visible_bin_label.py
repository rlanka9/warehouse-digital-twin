from pathlib import Path
from warehouse_des.runtime.runtime import ConcurrentWarehouseRuntime
from warehouse_des.runtime.model import WarehouseOrder


def test_runtime_falls_back_to_bin_catalog_when_wms_row_metadata_missing():
    cfg={
        'name':'bin-fallback','seed':1,
        'resources':{'picker':{'capacity':1}},
        'release':{'mode':'continuous'},
        'task_generation':{'mode':'discrete_order','bin_catalog':[{'access_node':'ACCESS-A','bin_name':'W011603','level':1}]},
        'dispatch':{'mode':'fifo'},
        'picking':{'actor_type':'picker','start_location':'DISPATCH','pick_seconds_per_stop':1,'return_to':None},
        'travel':{'picker_speed_ft_per_sec':4,'default_leg_ft':10},
        'traffic':{'enabled':False},'cost':{},
    }
    rt=ConcurrentWarehouseRuntime(cfg)
    rt.run([WarehouseOrder('450001',0,['ACCESS-A'],attributes={})])
    travel=next(e for e in rt.log if e.get('event')=='TRAVEL_BEGIN')
    pick=next(e for e in rt.log if e.get('event')=='PICK_START')
    assert travel.get('target_bin')=='W011603'
    assert pick.get('source_bin')=='W011603'


def test_canvas_label_has_a_dedicated_operational_destination_line():
    html=(Path(__file__).parents[1]/'studio'/'static'/'network_simulation.html').read_text(encoding='utf-8')
    assert "[v.t,v.status,v.destination,v.task]" in html
    assert "[visual.t,visual.status,visual.destination,visual.task]" in html
    assert "operationalDestination=e.operational_destination" in html
    assert "scenario:d.scenario||null" in html
    assert "labelStatus=w.status" in html
    assert "fallbackBinFor" not in html
