from pathlib import Path
from collections import defaultdict
import pandas as pd

from padc_app.canonical.models import (
    SourceReference, InboundOrder, InboundOrderLine,
    WarehouseOrder, WarehouseTask
)

RECEIVING_TYPES={"901","902","904"}

def first_col(df,names):
    return next((c for c in names if c in df.columns),None)

def clean(v): return str(v or "").strip()
def num(v,default=0.0):
    try:return float(v)
    except:return default

def classify_inbound_task(source_type,dest_type,movement_type):
    s=clean(source_type); d=clean(dest_type); mt=clean(movement_type)
    if s in RECEIVING_TYPES and d not in RECEIVING_TYPES:
        return "PUTAWAY"
    if s in RECEIVING_TYPES and d in RECEIVING_TYPES:
        return "RECEIVING_MOVE"
    if mt in {"101","103","105"}:
        return "RECEIVING"
    return ""

def load_sap_wm_inbound_backbone(ltap_path,warehouse_id):
    df=pd.read_csv(ltap_path,dtype=str,keep_default_na=False,low_memory=False)

    tanum=first_col(df,["TANUM","transfer_order"])
    tapos=first_col(df,["TAPOS","item"])
    matnr=first_col(df,["MATNR","material"])
    qty=first_col(df,["VSOLM","NISTA","MENGE","quantity"])
    uom=first_col(df,["MEINS","ALTME","uom"])
    src_bin=first_col(df,["VLPLA","source_bin"])
    dst_bin=first_col(df,["NLPLA","destination_bin"])
    src_type=first_col(df,["VLTYP","source_type","source_storage_type"])
    dst_type=first_col(df,["NLTYP","destination_type","destination_storage_type"])
    mtc=first_col(df,["BWLVS","movement_type"])
    conf=first_col(df,["PQUIT","confirmed","status"])

    inbound_ref=first_col(df,[
        "VBELN_IN","INBOUND_DELIVERY","INBOUND_DELIVERY_NUMBER",
        "ASN","ASN_ID","inbound_order_id"
    ])
    po_col=first_col(df,["EBELN","PURCHASE_ORDER","PO_NUMBER","purchase_order_id"])
    supplier_col=first_col(df,["LIFNR","VENDOR","SUPPLIER_ID","supplier_id"])

    if not tanum or not tapos:
        raise KeyError("Inbound backbone requires TANUM and TAPOS")

    tasks=[]
    order_index=defaultdict(list)

    for _,r in df.iterrows():
        st=clean(r[src_type]) if src_type else ""
        dt=clean(r[dst_type]) if dst_type else ""
        mt=clean(r[mtc]) if mtc else ""
        task_type=classify_inbound_task(st,dt,mt)
        if not task_type:
            continue

        to=clean(r[tanum]); item=clean(r[tapos])
        inbound=clean(r[inbound_ref]) if inbound_ref else ""
        c=clean(r[conf]) if conf else "X"
        status="CONFIRMED" if c not in {"","0","N","FALSE"} else "OPEN"

        task=WarehouseTask(
            task_id=f"{warehouse_id}-{to}-{item}",
            warehouse_id=warehouse_id,
            task_type=task_type,
            status=status,
            material_id=clean(r[matnr]) if matnr else "",
            quantity=num(r[qty]) if qty else 0.0,
            uom=clean(r[uom]) if uom else "",
            source_location_id=clean(r[src_bin]) if src_bin else "",
            destination_location_id=clean(r[dst_bin]) if dst_bin else "",
            warehouse_order_id=f"{warehouse_id}-TO-{to}",
            inbound_order_id=inbound,
            source=SourceReference(
                system="SAP_WM",
                object_type="TRANSFER_ORDER_ITEM",
                document_id=to,
                item_id=item,
                raw_reference={
                    "BWLVS":mt,
                    "sourceStorageType":st,
                    "destinationStorageType":dt,
                    "inboundReference":inbound,
                },
            ),
            extensions={
                "sapMovementType":mt,
                "sourceStorageType":st,
                "destinationStorageType":dt,
                "inboundClassification":"DERIVED_FROM_WM_TASK",
            },
        )
        tasks.append(task)
        order_index[to].append(task)

    warehouse_orders=[]
    for to,group in order_index.items():
        refs=sorted({t.inbound_order_id for t in group if t.inbound_order_id})
        types={t.task_type for t in group}
        process_type="INBOUND_PUTAWAY" if "PUTAWAY" in types else "INBOUND_RECEIVING"
        confirmed=sum(1 for t in group if t.status=="CONFIRMED")
        status="CONFIRMED" if confirmed==len(group) else ("PARTIALLY_CONFIRMED" if confirmed else "OPEN")

        warehouse_orders.append(WarehouseOrder(
            warehouse_order_id=f"{warehouse_id}-TO-{to}",
            warehouse_id=warehouse_id,
            process_type=process_type,
            status=status,
            inbound_order_id=refs[0] if len(refs)==1 else "",
            source=SourceReference(
                system="SAP_WM",
                object_type="TRANSFER_ORDER",
                document_id=to,
            ),
            extensions={
                "inboundReferences":refs,
                "taskCount":len(group),
                "derivedInboundProcess":True,
            },
        ))

    inbound_orders=[]
    if inbound_ref:
        groups=defaultdict(list)
        for t in tasks:
            if t.inbound_order_id:
                groups[t.inbound_order_id].append(t)

        for inbound,group in groups.items():
            mats=defaultdict(lambda:{"quantity":0.0,"uom":""})
            for t in group:
                mats[t.material_id]["quantity"]+=t.quantity
                if t.uom:mats[t.material_id]["uom"]=t.uom

            lines=[
                InboundOrderLine(
                    line_id=f"{inbound}-{i}",
                    material_id=mat,
                    quantity=vals["quantity"],
                    uom=vals["uom"],
                    source=SourceReference(
                        system="SAP_WM",
                        object_type="INBOUND_REFERENCE_DERIVED",
                        document_id=inbound,
                    ),
                )
                for i,(mat,vals) in enumerate(mats.items(),start=1)
            ]

            inbound_orders.append(InboundOrder(
                inbound_order_id=inbound,
                warehouse_id=warehouse_id,
                status="RECEIVED" if all(t.status=="CONFIRMED" for t in group) else "IN_PROCESS",
                purchase_order_id="",
                supplier_id="",
                lines=lines,
                source=SourceReference(
                    system="SAP_WM",
                    object_type="INBOUND_DELIVERY_REFERENCE",
                    document_id=inbound,
                ),
                extensions={
                    "derivedFromWarehouseTasks":True,
                    "taskCount":len(group),
                },
            ))

    metadata={
        "warehouse_id":warehouse_id,
        "source_system":"SAP_WM",
        "receiving_storage_types":sorted(RECEIVING_TYPES),
        "inbound_order_reference_field":inbound_ref,
        "purchase_order_reference_field":po_col,
        "supplier_reference_field":supplier_col,
        "classification_rule":"Source storage type 901/902/904 -> PUTAWAY/RECEIVING process",
        "notes":[
            "Inbound process is classified from WM task topology when explicit inbound references are absent.",
            "Canonical InboundOrder objects are created only when an actual inbound reference field is present.",
            "Purchase order and supplier references are reported when detected but are not synthesized."
        ],
    }
    return inbound_orders,warehouse_orders,tasks,metadata
