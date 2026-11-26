from studio.app import V024ExperimentRun, _v024_one_experiment

def demand(rate=86):
    return {'mode':'waveless','initialBacklog':8,'ratePerHour':rate,'pattern':'fixed','waveSize':40,'waveEveryMin':30,'waveDelayMin':0}

def resources(n):
    return [{'id':f'P{i:02d}','equipment_id':f'FL{i:02d}','enabled':True,'efficiency':1.0,'baseSpeed':4,'basePick':12,'confirm':4,'alignBase':4,'levelSeconds':2.5,'dropBase':18} for i in range(1,n+1)]

def test_experiment_is_python_des_fixed_horizon():
    r=V024ExperimentRun(name='baseline',demand=demand(),resources=resources(10))
    x=_v024_one_experiment(r,60,42,{'E':20,'W':40,'P':25,'R':15})
    assert x['engine']=='PYTHON_DES_CORE' and x['authority']=='python'
    assert x['horizon_min']==60
    assert x['arrived'] >= x['completed']
    assert x['end_backlog']==x['arrived']-x['completed']
    assert x['total_distance_ft'] > 0

def test_lower_supply_changes_des_result():
    a=_v024_one_experiment(V024ExperimentRun(name='10',demand=demand(140),resources=resources(10)),60,42,{'E':20,'W':40,'P':25,'R':15})
    b=_v024_one_experiment(V024ExperimentRun(name='6',demand=demand(140),resources=resources(6)),60,42,{'E':20,'W':40,'P':25,'R':15})
    assert a['resources']==10 and b['resources']==6
    assert a['completed'] >= b['completed']
