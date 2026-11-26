from pathlib import Path
import argparse,json,sys
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))

from padc_app.canonical.models import to_dict
from padc_app.adapters.sap_wm_inbound_adapter import load_sap_wm_inbound_backbone

def write_jsonl(path,records):
    with path.open("w",encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(to_dict(r),ensure_ascii=False)+"\n")

def main():
    p=argparse.ArgumentParser(description="Step 42: Build canonical inbound process backbone")
    p.add_argument("--warehouse",required=True)
    p.add_argument("--ltap",required=True)
    p.add_argument("--output-dir",required=True)
    a=p.parse_args()

    out=Path(a.output_dir);out.mkdir(parents=True,exist_ok=True)
    inbound_orders,warehouse_orders,tasks,metadata=load_sap_wm_inbound_backbone(a.ltap,a.warehouse)

    write_jsonl(out/"inbound_orders.jsonl",inbound_orders)
    write_jsonl(out/"inbound_warehouse_orders.jsonl",warehouse_orders)
    write_jsonl(out/"inbound_warehouse_tasks.jsonl",tasks)

    tf=pd.DataFrame([{
        "task_id":t.task_id,
        "warehouse_order_id":t.warehouse_order_id,
        "inbound_order_id":t.inbound_order_id,
        "task_type":t.task_type,
        "status":t.status,
        "material_id":t.material_id,
        "quantity":t.quantity,
        "uom":t.uom,
        "source_location_id":t.source_location_id,
        "destination_location_id":t.destination_location_id,
        "source_storage_type":t.extensions.get("sourceStorageType",""),
        "destination_storage_type":t.extensions.get("destinationStorageType",""),
    } for t in tasks])
    tf.to_csv(out/"inbound_process_tasks.csv",index=False)

    wo_rows=[]
    for wo in warehouse_orders:
        m=tf[tf["warehouse_order_id"]==wo.warehouse_order_id]
        wo_rows.append({
            "warehouse_order_id":wo.warehouse_order_id,
            "inbound_order_id":wo.inbound_order_id,
            "process_type":wo.process_type,
            "status":wo.status,
            "task_count":len(m),
            "confirmed_task_count":int((m["status"]=="CONFIRMED").sum()) if len(m) else 0,
            "unique_materials":int(m["material_id"].nunique()) if len(m) else 0,
            "total_quantity":float(m["quantity"].sum()) if len(m) else 0,
        })
    pd.DataFrame(wo_rows).to_csv(out/"inbound_process_warehouse_orders.csv",index=False)

    summary={
        **metadata,
        "counts":{
            "inbound_orders":len(inbound_orders),
            "warehouse_orders":len(warehouse_orders),
            "warehouse_tasks":len(tasks),
            "putaway_tasks":sum(1 for t in tasks if t.task_type=="PUTAWAY"),
            "receiving_tasks":sum(1 for t in tasks if t.task_type=="RECEIVING_MOVE"),
        },
        "process_chain":["InboundOrder","WarehouseOrder","WarehouseTask","Movement","InventoryEvent"]
    }
    (out/"inbound_process_backbone_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":main()
