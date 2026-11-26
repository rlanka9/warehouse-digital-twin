from pathlib import Path
import argparse,json,sys
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))

from padc_app.canonical.models import to_dict
from padc_app.adapters.sap_wm_process_adapter import load_sap_wm_process_backbone

def write_jsonl(path,records):
    with path.open("w",encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(to_dict(r),ensure_ascii=False)+"\n")

def main():
    p=argparse.ArgumentParser(description="Step 41: Build canonical process backbone from SAP WM")
    p.add_argument("--warehouse",required=True)
    p.add_argument("--ltap",required=True)
    p.add_argument("--output-dir",required=True)
    a=p.parse_args()

    out=Path(a.output_dir);out.mkdir(parents=True,exist_ok=True)
    outbound_orders,warehouse_orders,tasks,metadata=load_sap_wm_process_backbone(a.ltap,a.warehouse)

    write_jsonl(out/"outbound_orders.jsonl",outbound_orders)
    write_jsonl(out/"warehouse_orders.jsonl",warehouse_orders)
    write_jsonl(out/"warehouse_tasks.jsonl",tasks)

    task_rows=[{
        "task_id":t.task_id,
        "warehouse_order_id":t.warehouse_order_id,
        "outbound_order_id":t.outbound_order_id,
        "task_type":t.task_type,
        "status":t.status,
        "material_id":t.material_id,
        "quantity":t.quantity,
        "uom":t.uom,
        "source_location_id":t.source_location_id,
        "destination_location_id":t.destination_location_id,
        "source_system":t.source.system if t.source else "",
    } for t in tasks]
    tf=pd.DataFrame(task_rows)
    tf.to_csv(out/"process_tasks.csv",index=False)

    wo_rows=[]
    for wo in warehouse_orders:
        m=tf[tf["warehouse_order_id"]==wo.warehouse_order_id]
        wo_rows.append({
            "warehouse_order_id":wo.warehouse_order_id,
            "outbound_order_id":wo.outbound_order_id,
            "process_type":wo.process_type,
            "status":wo.status,
            "task_count":len(m),
            "confirmed_task_count":int((m["status"]=="CONFIRMED").sum()),
            "unique_materials":int(m["material_id"].nunique()),
            "total_quantity":float(m["quantity"].sum()),
        })
    pd.DataFrame(wo_rows).to_csv(out/"process_warehouse_orders.csv",index=False)

    summary={
        **metadata,
        "counts":{
            "outbound_orders":len(outbound_orders),
            "warehouse_orders":len(warehouse_orders),
            "warehouse_tasks":len(tasks),
            "confirmed_tasks":sum(1 for t in tasks if t.status=="CONFIRMED"),
        },
        "process_chain":[
            "OutboundOrder","WarehouseOrder","WarehouseTask","Movement","InventoryEvent"
        ]
    }
    (out/"process_backbone_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":main()
