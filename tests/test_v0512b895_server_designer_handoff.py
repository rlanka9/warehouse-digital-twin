from pathlib import Path
from fastapi.testclient import TestClient
from unittest.mock import patch
from studio.app import app, DESIGNER_PROJECT_HANDOFFS

client=TestClient(app)

def tiny_master():
    return {
        "warehouse_number":"PA2",
        "summary":{},
        "locations":[],
        "storage_structures":[],
        "layout_mapping":{"physical_aisles":[]},
    }

def test_server_side_designer_handoff_is_one_time_and_avoids_local_storage():
    compiled={
        "schema":"warehouse-simulation-project-v1",
        "warehouses":[{"id":"W1","name":"PA2","layout":{}}],
        "active_warehouse_id":"W1",
        "spatial_compilation":{"summary":{"physical_aisles":9,"rack_faces":18,"bins":6371}},
    }
    with patch('studio.app.build_designer_project',return_value=compiled):
        r=client.post('/api/spatial-master/designer-project/handoff',json={"master":tiny_master(),"canvas":{"width_px":926,"height_px":723},"feet_per_px":0.5,"background":{"name":"layout.png","data_url":"data:image/png;base64,AAAA"}})
    assert r.status_code==200
    token=r.json()['token']
    assert token in DESIGNER_PROJECT_HANDOFFS
    g=client.get('/api/spatial-master/designer-project/handoff/'+token)
    assert g.status_code==200 and g.json()['schema']=='warehouse-simulation-project-v1'
    assert client.get('/api/spatial-master/designer-project/handoff/'+token).status_code==404

    sm=(Path(__file__).resolve().parents[1]/'studio/static/spatial_master.html').read_text()
    des=(Path(__file__).resolve().parents[1]/'studio/static/travel_path_designer.html').read_text()
    assert "localStorage.setItem('spatialMasterDesignerProject'" not in sm
    assert "spatial_token" in sm and "spatial_token" in des
    assert "/api/spatial-master/designer-project/handoff/" in des
