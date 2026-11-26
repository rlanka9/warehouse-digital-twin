from warehouse_des.runtime.runtime import ConcurrentWarehouseRuntime
from warehouse_des.runtime.model import WarehouseOrder


def base_cfg(capacity=1, worker_count=1):
    return {
        'seed': 1,
        'physical_mode': 'legacy',
        'resources': {'forklift': {'capacity': capacity}},
        'travel': {'forklift_speed_ft_per_sec': 6, 'default_leg_ft': 60},
        'picking': {
            'actor_type': 'forklift',
            'worker_count': worker_count,
            'start_location': 'POOL',
            'return_to': 'DROP',
            'pick_seconds_per_stop': 0,
            'drop_seconds_per_task': 0,
        },
        'release': {'mode': 'continuous'},
        'task_generation': {'mode': 'discrete_order'},
        'material_flow': {
            'enabled': True,
            'stages': [
                {'step': 'packing', 'node_id': 'PACK', 'name': 'Consolidation', 'role': 'consolidation', 'processing_time_s': 0, 'input_mode': 'forklift', 'output_mode': 'forklift', 'terminate': False},
                {'step': 'loading', 'node_id': 'LOAD', 'name': 'Loading', 'role': 'loading', 'processing_time_s': 0, 'input_mode': 'forklift', 'output_mode': 'forklift', 'terminate': True},
            ],
        },
    }


def test_physical_carrier_registry_matches_forklift_capacity():
    rt = ConcurrentWarehouseRuntime(base_cfg(capacity=3, worker_count=1))
    rt.prepare([])
    forklifts = [w for w in rt.workers if w.worker_type == 'forklift']
    assert len(forklifts) == 3
    assert len({w.id for w in forklifts}) == 3


def test_material_can_bind_just_released_picking_forklift_without_grant_race():
    rt = ConcurrentWarehouseRuntime(base_cfg(capacity=1, worker_count=1))
    order = WarehouseOrder(id='O-1', release_time=0, stops=['BIN-1'])
    rt.prepare([order])
    rt.env.run(max_events=5000)
    assert not any('No free forklift carrier found after resource grant' in str(e) for e in rt.log)
    names = [e['event'] for e in rt.log if e.get('material_id') == 'LOAD:T-O-1']
    # Task IDs vary by generator implementation; fall back to global material events.
    if not names:
        names = [e['event'] for e in rt.log if str(e.get('material_id','')).startswith('LOAD:')]
    assert 'TRANSPORT_ASSIGNED' in names
    assert 'MATERIAL_COMPLETE' in names
