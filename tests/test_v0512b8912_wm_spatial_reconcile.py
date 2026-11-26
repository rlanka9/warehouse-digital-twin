from io import BytesIO
from openpyxl import Workbook
from fastapi.testclient import TestClient
from studio.app import app
from pathlib import Path


def test_wm_parser_understands_combined_ltak_ltap_export_columns():
    wb=Workbook(); ws=wb.active
    ws.append(["WhN","TO Number","Item","MTy","Created","C","Conf.Date","Material","Plnt","C","Conf.dt.","Conf.t.","Typ","Source Bin","Typ","Dest. Bin","Delivery"])
    ws.append(["PA2","201","1","601",None,"X",None,"MAT1","1083","X",None,None,"500","P056502","916","612345","612345"])
    bio=BytesIO(); wb.save(bio)
    c=TestClient(app)
    r=c.post('/api/designer/wm-workload/parse?filename=test.xlsx',content=bio.getvalue(),headers={'Content-Type':'application/octet-stream'})
    assert r.status_code==200, r.text
    d=r.json(); assert d['count']==1
    row=d['rows'][0]
    assert row['source_storage_type']=='500'
    assert row['source_bin']=='P056502'
    assert row['destination_storage_type']=='916'
    assert row['destination_bin']=='612345'
    assert row['movement_type']=='601'


def test_wm_spatial_reconciliation_moved_to_data_sap_and_designer_links_there():
    designer=Path('studio/static/travel_path_designer.html').read_text(encoding='utf-8')
    data=Path('studio/static/data_sap.html').read_text(encoding='utf-8')
    assert 'Production WMS workload reconciliation is managed from <b>Data / SAP</b>' in designer
    assert 'href="/data"' in designer
    assert 'Upload & Reconcile' in data
    assert 'AI-assisted reconciliation suggestions' in data
    assert 'Ready Real WMS Data' in data
    assert 'Run resolved tasks only' in data
