from pathlib import Path
import json
from warehouse_des.physical import WarehouseNetwork, CalibratedWarehouseGeometry
from warehouse_des.omniverse import export_usda


def make_net():
    d={"nodes":[
        {"id":"BIN::PA2::400::W010101","kind":"bin","x":999,"y":999,"zone":"W","metadata":{"zone":"W","aisle":"1","bay":"1","storage_bin":"W010101"}},
        {"id":"BIN::PA2::400::W011001","kind":"bin","x":1001,"y":1000,"zone":"W","metadata":{"zone":"W","aisle":"1","bay":"10","storage_bin":"W011001"}},
        {"id":"BIN::PA2::400::W020101","kind":"bin","x":1200,"y":1100,"zone":"W","metadata":{"zone":"W","aisle":"2","bay":"1","storage_bin":"W020101"}},
        {"id":"SHIPPING::PA2","kind":"shipping","x":0,"y":0,"metadata":{}}
    ],"edges":[
        {"id":"e1","a":"BIN::PA2::400::W010101","b":"BIN::PA2::400::W011001","distance_ft":10},
        {"id":"e2","a":"BIN::PA2::400::W011001","b":"BIN::PA2::400::W020101","distance_ft":10},
        {"id":"e3","a":"BIN::PA2::400::W020101","b":"SHIPPING::PA2","distance_ft":10}
    ]}
    n=WarehouseNetwork.from_dict(d)
    n.logical_anchors={"DISPATCH":"SHIPPING::PA2","STAGE":"SHIPPING::PA2","SHIPPING":"SHIPPING::PA2"}
    return n


def model():
    return {"fidelity":"CALIBRATED_SCHEMATIC","canvas":{"width":920,"height":690},"blocks":{"W":{"x":292,"y":32,"width":230,"height":225,"orientation":"vertical","label":"W"}},"cross_aisles":[{"id":"H1","x1":35,"y1":270,"x2":535,"y2":270}],"anchors":{"DISPATCH":{"x":622,"y":525},"STAGE":{"x":622,"y":455},"SHIPPING":{"x":622,"y":525}},"service_areas":[{"id":"SHIPPING","label":"SHIPPING","kind":"shipping","x":555,"y":500,"width":135,"height":60}]}


def test_calibrated_geometry_uses_floor_model_not_raw_graph_xy():
    g=CalibratedWarehouseGeometry(make_net(),model())
    nid,p=g._resolve("BIN::PA2::400::W010101")
    assert p[0] < 600 and p[1] < 300
    layout=g.layout()
    assert layout["fidelity"]=="CALIBRATED_SCHEMATIC"
    assert layout["counts"]["zones"]==1
    assert layout["counts"]["aisles"]==2


def test_usda_export(tmp_path):
    layout=CalibratedWarehouseGeometry(make_net(),model()).layout()
    out=export_usda(layout,tmp_path/"pa2.usda")
    text=out.read_text()
    assert text.startswith("#usda 1.0")
    assert 'wh:fidelity = "CALIBRATED_SCHEMATIC"' in text
    assert 'def Cube "Zone_W"' in text
