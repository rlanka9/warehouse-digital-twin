from warehouse_des.core import Environment, Resource
from warehouse_des.model import Entity
from warehouse_des.travel import TravelProfile, TravelEngine
from fastapi.testclient import TestClient
from studio.app import app

client=TestClient(app)

def test_health_043():
    r=client.get('/api/health'); assert r.status_code==200; assert r.json()['version']=='0.9.0'

def test_separate_worker_and_equipment():
    env=Environment(); resources={'forklift_operator':Resource(env,1,'forklift_operator'),'forklift':Resource(env,1,'forklift')}; log=[]
    profile=TravelProfile.from_dict({'name':'Forklift','movement_type':'manual_equipment','pattern':'point_to_point','speed_ft_per_sec':5,'resources':[{'name':'forklift_operator'},{'name':'forklift'}],'cost':{'labor_per_hour':30,'equipment_per_hour':20},'congestion':{'enabled':False}})
    eng=TravelEngine(env,resources,log); e=Entity('E1')
    def p():
        result=yield from eng.execute_segment(e,profile,'A','B',300); assert result['travel_seconds']==60; assert result['operating_cost']>0
    env.process(p()); env.run(); start=[x for x in log if x['event']=='TRAVEL_SEGMENT_START'][0]; assert start['resources']==['forklift_operator','forklift']

def test_observed_and_simulated_side_by_side():
    env=Environment(); resources={'agv':Resource(env,1,'agv')}; log=[]
    profile=TravelProfile.from_dict({'name':'AGV','movement_type':'automated','pattern':'dynamic_dispatch','speed_ft_per_sec':5,'resources':[{'name':'agv'}],'congestion':{'enabled':False}})
    eng=TravelEngine(env,resources,log); e=Entity('E1')
    def p(): yield from eng.execute_segment(e,profile,'A','B',300,{'travel_seconds':75,'capture_method':'telemetry'})
    env.process(p());env.run(); end=[x for x in log if x['event']=='TRAVEL_SEGMENT_END'][0]
    assert end['simulated']['travel_seconds']==60 and end['observed']['travel_seconds']==75 and end['variance_seconds']==15

def test_cost_energy_and_fixed():
    env=Environment(); resources={'asrs':Resource(env,1,'asrs')}; log=[]
    profile=TravelProfile.from_dict({'name':'ASRS','movement_type':'automated','pattern':'point_to_point','speed_ft_per_sec':10,'resources':[{'name':'asrs'}],'cost':{'equipment_per_hour':30,'energy_per_hour':6,'fixed_per_move':1},'congestion':{'enabled':False}})
    eng=TravelEngine(env,resources,log); e=Entity('E1')
    def p():
        result=yield from eng.execute_segment(e,profile,'A','B',600); assert abs(result['operating_cost']-1.6)<1e-9
    env.process(p());env.run()
