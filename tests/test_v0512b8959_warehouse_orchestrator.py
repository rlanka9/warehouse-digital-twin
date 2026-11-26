from pathlib import Path
from warehouse_des.runtime.runtime import ConcurrentWarehouseRuntime
from warehouse_des.runtime.model import WarehouseOrder


def _cfg(workers=1, dispatch='fifo'):
    return {
        'name':'orchestrator-test','seed':1,
        'resources':{'forklift':{'capacity':workers}},
        'release':{'mode':'continuous'},
        'task_generation':{'mode':'discrete_order'},
        'dispatch':{'mode':dispatch},
        'picking':{
            'actor_type':'forklift','worker_count':workers,'start_location':'DISPATCH',
            'return_to':'STAGE','pick_seconds_per_stop':60,'drop_seconds_per_task':60,
        },
        'travel':{'forklift_speed_ft_per_sec':10,'default_leg_ft':600},
        'congestion':{'enabled':False},
        'cost':{},
    }


def test_one_orchestrator_owns_assignment_and_resource_finishes_before_next_job():
    rt=ConcurrentWarehouseRuntime(_cfg(1))
    orders=[WarehouseOrder('O1',0,['W0101']),WarehouseOrder('O2',0,['W0102'])]
    s=rt.run(orders)
    assert s['tasks_completed']==2
    ev=rt.log
    a1=next(e for e in ev if e['event']=='ORCHESTRATOR_JOB_ASSIGNED' and e['task_id']=='T-O1')
    c1=next(e for e in ev if e['event']=='ORCHESTRATOR_JOB_COMPLETE' and e['task_id']=='T-O1')
    a2=next(e for e in ev if e['event']=='ORCHESTRATOR_JOB_ASSIGNED' and e['task_id']=='T-O2')
    assert a1['worker_id']=='FORKLIFT-001'
    assert a2['worker_id']=='FORKLIFT-001'
    assert a2['time_min'] >= c1['time_min']
    # The second job remains queued while the first resource owns O1.
    q2=next(e for e in ev if e['event']=='ORCHESTRATOR_JOB_QUEUED' and e['task_id']=='T-O2')
    assert q2['time_min'] <= a1['time_min']
    assert s['orchestrator']['complete']==2
    assert s['orchestrator']['active']==0
    assert s['orchestrator']['queued']==0


def test_resource_executor_emits_explicit_execution_states_but_keeps_same_job_owner():
    rt=ConcurrentWarehouseRuntime(_cfg(1))
    rt.run([WarehouseOrder('O1',0,['W0101','W0102'])])
    states=[e['execution_state'] for e in rt.log if e['event']=='RESOURCE_EXECUTION_STATE' and e['task_id']=='T-O1']
    assert 'EXECUTING_JOB' in states
    assert 'TRAVELING_TO_PICK' in states
    assert 'PICKING' in states
    assert 'TRAVELING_TO_DROP' in states
    assert 'DROPPING' in states
    assigned=next(e for e in rt.log if e['event']=='ORCHESTRATOR_JOB_ASSIGNED')
    completed=next(e for e in rt.log if e['event']=='ORCHESTRATOR_JOB_COMPLETE')
    assert assigned['worker_id']==completed['worker_id']=='FORKLIFT-001'


def test_live_ui_exposes_orchestrator_and_executor_states():
    root=Path(__file__).resolve().parents[1]
    html=(root/'studio/static/network_simulation.html').read_text(encoding='utf-8')
    runtime=(root/'warehouse_des/runtime/runtime.py').read_text(encoding='utf-8')
    orch=(root/'warehouse_des/runtime/orchestrator.py').read_text(encoding='utf-8')
    assert 'Warehouse Orchestrator' in html
    assert 'ORCHESTRATOR_JOB_ASSIGNED' in html
    assert 'RESOURCE_EXECUTION_STATE' in html
    assert 'wait_for_assignment' in runtime
    assert 'self.pool.pop' not in runtime
    assert 'class WarehouseOrchestrator' in orch
    assert 'job_owner' in orch
