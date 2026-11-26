from pathlib import Path
import argparse
from warehouse_des.physical import load_network
from warehouse_des.physical.spatial_model import CalibratedWarehouseGeometry, load_spatial_model
from warehouse_des.omniverse import export_usda

ROOT=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description="Export PA2 calibrated warehouse spatial model to OpenUSD USDA")
p.add_argument("graph", help="PA2 physical graph path (.json or .graphml)")
p.add_argument("--spatial", default=str(ROOT/"config"/"spatial"/"pa2_spatial_model.json"))
p.add_argument("--out", default=str(ROOT/"exports"/"PA2_Warehouse.usda"))
a=p.parse_args()
net=load_network(a.graph,warehouse="PA2")
geom=CalibratedWarehouseGeometry(net,load_spatial_model(a.spatial))
layout=geom.layout()
out=export_usda(layout,a.out,"PA2")
print(f"OpenUSD exported: {out}")
print(f"fidelity={layout['fidelity']} zones={layout['counts']['zones']} aisles={layout['counts']['aisles']} racks={layout['counts']['rack_blocks']}")
