from pathlib import Path
import argparse, json, sys

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))

from padc_app.canonical.models import to_dict
from padc_app.adapters.sap_wm_adapter import (
    load_sap_wm_tasks,
    load_sap_wm_inventory,
    tasks_to_movements,
)
from padc_app.canonical.events import (
    task_confirmed_event,
    movement_event,
)

def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(to_dict(record), ensure_ascii=False) + "\n")

def main():
    p=argparse.ArgumentParser(description="Step 40: SAP WM -> canonical warehouse model")
    p.add_argument("--warehouse",required=True)
    p.add_argument("--ltap",required=True)
    p.add_argument("--lqua",required=True)
    p.add_argument("--output-dir",required=True)
    a=p.parse_args()

    out=Path(a.output_dir)
    out.mkdir(parents=True,exist_ok=True)

    tasks=load_sap_wm_tasks(a.ltap,a.warehouse)
    inventory=load_sap_wm_inventory(a.lqua,a.warehouse)
    movements=tasks_to_movements(tasks)

    events=[task_confirmed_event(t) for t in tasks]
    events += [movement_event(m) for m in movements]

    write_jsonl(out/"warehouse_tasks.jsonl",tasks)
    write_jsonl(out/"inventory_positions.jsonl",inventory)
    write_jsonl(out/"movements.jsonl",movements)
    write_jsonl(out/"operational_events.jsonl",events)

    summary={
        "warehouse":a.warehouse,
        "warehouse_tasks":len(tasks),
        "inventory_positions":len(inventory),
        "movements":len(movements),
        "operational_events":len(events),
        "outputs":{
            "warehouse_tasks":str(out/"warehouse_tasks.jsonl"),
            "inventory_positions":str(out/"inventory_positions.jsonl"),
            "movements":str(out/"movements.jsonl"),
            "operational_events":str(out/"operational_events.jsonl"),
        }
    }
    (out/"canonical_export_summary.json").write_text(
        json.dumps(summary,indent=2),
        encoding="utf-8"
    )
    print(json.dumps(summary,indent=2))

if __name__=="__main__":
    main()
