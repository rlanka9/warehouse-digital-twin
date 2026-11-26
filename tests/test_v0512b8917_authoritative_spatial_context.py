from fastapi.testclient import TestClient
from studio import app as appmod
from studio.app import app


def _large_package(n=1000):
    bins=[{"bin_name":f"P05{i:04d}","storage_type":"500","physical_aisle_id":"PA::P::A05","access_node_id":f"ACCESS::{i}"} for i in range(n)]
    return {"warehouse_id":"wh_full","warehouse_name":"PADC Full Spatial","layout":{"racks":[{"id":"R1","bins":bins}]}}


def test_authoritative_designer_spatial_context_preserves_full_bin_count():
    appmod.CURRENT_DESIGNER_SPATIAL_CONTEXT=None
    c=TestClient(app)
    p=_large_package(2500)
    r=c.post('/api/designer/current-spatial-context',json={"package":p})
    assert r.status_code==200, r.text
    assert r.json()['spatial_bins']==2500
    ctx=c.get('/api/designer/current-spatial-context').json()
    assert ctx['available'] is True
    assert ctx['spatial_bins']==2500
    assert ctx['warehouse_name']=='PADC Full Spatial'


def test_reconcile_current_uses_authoritative_server_context(tmp_path, monkeypatch):
    monkeypatch.setattr(appmod, "SPATIAL_CONTEXT_STATE_FILE", tmp_path / "context.json")
    appmod.CURRENT_DESIGNER_SPATIAL_CONTEXT=None
    c=TestClient(app)
    p={"warehouse_id":"wh1","warehouse_name":"PA2","layout":{"racks":[{"id":"R1","bins":[{"bin_name":"P056502","storage_type":"500","physical_aisle_id":"PA::P::A05","access_node_id":"ACCESS::PA2:500:P056502"}]}]}}
    assert c.post('/api/designer/current-spatial-context',json={"package":p}).status_code==200
    rows=[{"warehouse":"PA2","to_number":"100","item":"1","movement_type":"601","material":"MAT1","source_storage_type":"500","source_bin":"P056502","destination_storage_type":"916","destination_bin":"D1","delivery":"DEL1","confirm_datetime":"2026-11-18T06:00:00"}]
    rr=c.post('/api/data/sap/reconcile-current',json={"filename":"wm.xlsx","rows":rows})
    assert rr.status_code==200, rr.text
    d=rr.json()
    assert d['source_resolved']==1
    assert d['source_unresolved']==0
    assert d['applied_warehouse_id']=='wh1'
