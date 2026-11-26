from pathlib import Path
import pandas as pd
from padc_app.canonical.models import SourceReference, WarehouseTask, Movement, InventoryPosition

def _first_col(df,names):
    return next((c for c in names if c in df.columns),None)

def _clean(v): return str(v or "").strip()
def _num(v,default=0.0):
    try:return float(v)
    except:return default

def load_sap_wm_tasks(ltap_path,warehouse_id):
    df=pd.read_csv(ltap_path,dtype=str,keep_default_na=False,low_memory=False)
    tanum=_first_col(df,["TANUM","transfer_order"]);tapos=_first_col(df,["TAPOS","item"])
    matnr=_first_col(df,["MATNR","material"]);qty=_first_col(df,["VSOLM","NISTA","MENGE","quantity"])
    uom=_first_col(df,["MEINS","ALTME","uom"]);src=_first_col(df,["VLPLA","source_bin"])
    dst=_first_col(df,["NLPLA","destination_bin"]);bwlvs=_first_col(df,["BWLVS","movement_type"])
    if not tanum or not tapos: raise KeyError("LTAP requires TANUM and TAPOS")
    out=[]
    for _,r in df.iterrows():
        doc=_clean(r[tanum]);item=_clean(r[tapos]);mt=_clean(r[bwlvs]) if bwlvs else ""
        task_type="PICK" if mt=="601" else ("INTERNAL_MOVE" if mt=="999" else "MOVE")
        out.append(WarehouseTask(
            task_id=f"{warehouse_id}-{doc}-{item}",warehouse_id=warehouse_id,
            task_type=task_type,status="CONFIRMED",
            material_id=_clean(r[matnr]) if matnr else "",
            quantity=_num(r[qty]) if qty else 0.0,uom=_clean(r[uom]) if uom else "",
            source_location_id=_clean(r[src]) if src else "",
            destination_location_id=_clean(r[dst]) if dst else "",
            source=SourceReference(system="SAP_WM",object_type="TRANSFER_ORDER_ITEM",
                document_id=doc,item_id=item,raw_reference={"BWLVS":mt}),
            extensions={"sapMovementType":mt},
        ))
    return out

def tasks_to_movements(tasks):
    return [Movement(
        movement_id=f"MOVE-{t.task_id}",warehouse_id=t.warehouse_id,task_id=t.task_id,
        movement_type=t.task_type,source_location_id=t.source_location_id,
        destination_location_id=t.destination_location_id,material_id=t.material_id,
        quantity=t.quantity,uom=t.uom,event_time=t.confirmed_time,source=t.source
    ) for t in tasks]

def load_sap_wm_inventory(lqua_path,warehouse_id):
    df=pd.read_csv(lqua_path,dtype=str,keep_default_na=False,low_memory=False)
    mat=_first_col(df,["MATNR","material"]);bin_=_first_col(df,["LGPLA","storage_bin"])
    qty=_first_col(df,["VERME","GESME","quantity"]);uom=_first_col(df,["MEINS","uom"])
    quant=_first_col(df,["LQNUM","quant"]);hu=_first_col(df,["LENUM","storage_unit","handling_unit"])
    stock=_first_col(df,["BESTQ","stock_status"])
    if not mat or not bin_: raise KeyError("LQUA requires MATNR and LGPLA")
    out=[]
    for i,r in df.iterrows():
        qid=_clean(r[quant]) if quant else str(i)
        out.append(InventoryPosition(
            inventory_id=f"{warehouse_id}-{qid}",warehouse_id=warehouse_id,
            material_id=_clean(r[mat]),location_id=_clean(r[bin_]),
            quantity=_num(r[qty]) if qty else 0.0,uom=_clean(r[uom]) if uom else "",
            stock_status=_clean(r[stock]) if stock else "",
            handling_unit_id=_clean(r[hu]) if hu else "",quant_id=qid,
            source=SourceReference(system="SAP_WM",object_type="QUANT",document_id=qid)
        ))
    return out
