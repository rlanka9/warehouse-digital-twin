from pathlib import Path
from collections import defaultdict
import pandas as pd

from padc_app.canonical.models import (
    SourceReference, OutboundOrder, OutboundOrderLine,
    WarehouseOrder, WarehouseTask
)

def first_col(df,names):
    return next((c for c in names if c in df.columns),None)

def clean(v): return str(v or "").strip()

def num(v,default=0.0):
    try:return float(v)
    except:return default

def infer_task_type(mt):
    mt=clean(mt)
    if mt=="601": return "PICK"
    if mt=="999": return "INTERNAL_MOVE"
    if mt in {"309","311","321","343","353","551","712"}:
        return "TRANSFER_OR_REPLENISHMENT"
    return "MOVE"

def load_sap_wm_process_backbone(ltap_path,warehouse_id):
    df=pd.read_csv(ltap_path,dtype=str,keep_default_na=False,low_memory=False)

    tanum=first_col(df,["TANUM","transfer_order","warehouse_order_id"])
    tapos=first_col(df,["TAPOS","item","task_item"])
    matnr=first_col(df,["MATNR","material"])
    qty=first_col(df,["VSOLM","NISTA","MENGE","quantity"])
    uom=first_col(df,["MEINS","ALTME","uom"])
    src=first_col(df,["VLPLA","source_bin"])
    dst=first_col(df,["NLPLA","destination_bin"])
    mtc=first_col(df,["BWLVS","movement_type"])
    conf=first_col(df,["PQUIT","confirmed","status"])
    delivery_col=first_col(df,[
        "VBELN","VBELN_VL","DELIVERY","DELIVERY_NUMBER",
        "OUTBOUND_DELIVERY","outbound_order_id"
    ])
    if not tanum or not tapos:
        raise KeyError("Process backbone requires TANUM and TAPOS")

    tasks=[]
    order_index=defaultdict(list)

    for _,r in df.iterrows():
        to=clean(r[tanum]); item=clean(r[tapos])
        delivery=clean(r[delivery_col]) if delivery_col else ""
        mt=clean(r[mtc]) if mtc else ""
        c=clean(r[conf]) if conf else "X"
        status="CONFIRMED" if c not in {"","0","N","FALSE"} else "OPEN"

        task=WarehouseTask(
            task_id=f"{warehouse_id}-{to}-{item}",
            warehouse_id=warehouse_id,
            task_type=infer_task_type(mt),
            status=status,
            material_id=clean(r[matnr]) if matnr else "",
            quantity=num(r[qty]) if qty else 0.0,
            uom=clean(r[uom]) if uom else "",
            source_location_id=clean(r[src]) if src else "",
            destination_location_id=clean(r[dst]) if dst else "",
            warehouse_order_id=f"{warehouse_id}-TO-{to}",
            outbound_order_id=delivery,
            source=SourceReference(
                system="SAP_WM",
                object_type="TRANSFER_ORDER_ITEM",
                document_id=to,
                item_id=item,
                raw_reference={"BWLVS":mt,"deliveryReference":delivery},
            ),
            extensions={"sapMovementType":mt},
        )
        tasks.append(task)
        order_index[to].append(task)

    warehouse_orders=[]
    for to,group in order_index.items():
        deliveries=sorted({t.outbound_order_id for t in group if t.outbound_order_id})
        types={t.task_type for t in group}
        if types=={"PICK"}: process_type="OUTBOUND_PICK"
        elif "PICK" in types: process_type="MIXED_OUTBOUND"
        elif "TRANSFER_OR_REPLENISHMENT" in types: process_type="TRANSFER_OR_REPLENISHMENT"
        else: process_type="WAREHOUSE_MOVE"

        confirmed=sum(1 for t in group if t.status=="CONFIRMED")
        status="CONFIRMED" if confirmed==len(group) else ("PARTIALLY_CONFIRMED" if confirmed else "OPEN")

        warehouse_orders.append(WarehouseOrder(
            warehouse_order_id=f"{warehouse_id}-TO-{to}",
            warehouse_id=warehouse_id,
            process_type=process_type,
            status=status,
            outbound_order_id=deliveries[0] if len(deliveries)==1 else "",
            source=SourceReference(
                system="SAP_WM",
                object_type="TRANSFER_ORDER",
                document_id=to,
            ),
            extensions={"deliveryReferences":deliveries,"taskCount":len(group)},
        ))

    outbound_orders=[]
    if delivery_col:
        delivery_groups=defaultdict(list)
        for t in tasks:
            if t.outbound_order_id:
                delivery_groups[t.outbound_order_id].append(t)

        for delivery,group in delivery_groups.items():
            mats=defaultdict(lambda:{"quantity":0.0,"uom":""})
            for t in group:
                mats[t.material_id]["quantity"]+=t.quantity
                if t.uom:mats[t.material_id]["uom"]=t.uom

            lines=[
                OutboundOrderLine(
                    line_id=f"{delivery}-{i}",
                    material_id=mat,
                    quantity=vals["quantity"],
                    uom=vals["uom"],
                    source=SourceReference(
                        system="SAP_WM",
                        object_type="DELIVERY_REFERENCE_DERIVED",
                        document_id=delivery,
                    ),
                )
                for i,(mat,vals) in enumerate(mats.items(),start=1)
            ]

            outbound_orders.append(OutboundOrder(
                outbound_order_id=delivery,
                warehouse_id=warehouse_id,
                status="CONFIRMED" if all(t.status=="CONFIRMED" for t in group) else "IN_PROCESS",
                lines=lines,
                source=SourceReference(
                    system="SAP_WM",
                    object_type="OUTBOUND_DELIVERY_REFERENCE",
                    document_id=delivery,
                ),
                extensions={"derivedFromWarehouseTasks":True,"taskCount":len(group)},
            ))

    metadata={
        "warehouse_id":warehouse_id,
        "source_system":"SAP_WM",
        "outbound_order_reference_field":delivery_col,
        "warehouse_order_mapping":"SAP WM Transfer Order -> Canonical WarehouseOrder",
        "warehouse_task_mapping":"SAP WM Transfer Order Item -> Canonical WarehouseTask",
        "notes":[
            "SAP WM Transfer Order is used as the V1 canonical WarehouseOrder work grouping.",
            "OutboundOrder objects are created only when the extract contains a delivery reference."
        ],
    }

    return outbound_orders,warehouse_orders,tasks,metadata
