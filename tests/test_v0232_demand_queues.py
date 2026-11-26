from studio.app import V023RunRequest, _v023_tasks


def test_synthetic_demand_spans_full_modeled_aisle_catalog():
    q=V023RunRequest(horizon_min=60, initial_backlog=200, rate_per_hour=0, seed=7,
                     zone_mix={'E':25,'W':25,'P':25,'R':25})
    tasks=_v023_tasks(q)
    zones={t.aisle[0] for t in tasks}
    assert zones == {'E','W','P','R'}
    assert len({t.aisle for t in tasks}) > 20


def test_manual_injection_uses_requested_aisle_bin_and_release_time():
    q=V023RunRequest(horizon_min=30, initial_backlog=0, rate_per_hour=0,
                     manual_tasks=[{'zone':'W','aisle':7,'column':45,'level':5,'quantity':3,'release_time':12.5}])
    tasks=_v023_tasks(q)
    manual=[t for t in tasks if t.id.startswith('MAN-')]
    assert len(manual)==3
    assert all(t.location=='W074505' for t in manual)
    assert all(t.aisle=='W07' for t in manual)
    assert all(t.release_time==12.5 for t in manual)


def test_random_arrival_pattern_is_supported():
    q=V023RunRequest(horizon_min=30, initial_backlog=0, rate_per_hour=60, demand_pattern='random', seed=42)
    tasks=_v023_tasks(q)
    releases=[t.release_time for t in tasks]
    assert releases == sorted(releases)
    assert len(set(round(x,6) for x in releases[:8])) > 3
