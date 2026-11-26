from uuid import uuid4
from datetime import datetime, timezone
from padc_app.canonical.models import OperationalEvent

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def task_confirmed_event(task):
    return OperationalEvent(
        event_id=str(uuid4()),
        event_type="WAREHOUSE_TASK_CONFIRMED",
        event_time=task.confirmed_time or now_iso(),
        warehouse_id=task.warehouse_id,
        object_type="WAREHOUSE_TASK",
        object_id=task.task_id,
        source_system=task.source.system if task.source else "UNKNOWN",
        correlation={
            "taskId":task.task_id,
            "warehouseOrderId":task.warehouse_order_id,
            "outboundOrderId":task.outbound_order_id,
            "inboundOrderId":task.inbound_order_id
        },
        payload={
            "taskType":task.task_type,
            "materialId":task.material_id,
            "quantity":task.quantity,
            "uom":task.uom,
            "sourceLocationId":task.source_location_id,
            "destinationLocationId":task.destination_location_id
        }
    )

def movement_event(m):
    return OperationalEvent(
        event_id=str(uuid4()),
        event_type="WAREHOUSE_MOVEMENT_EXECUTED",
        event_time=m.event_time or now_iso(),
        warehouse_id=m.warehouse_id,
        object_type="MOVEMENT",
        object_id=m.movement_id,
        source_system=m.source.system if m.source else "UNKNOWN",
        correlation={
            "taskId":m.task_id,
            "movementId":m.movement_id
        },
        payload={
            "movementType":m.movement_type,
            "materialId":m.material_id,
            "quantity":m.quantity,
            "uom":m.uom,
            "sourceLocationId":m.source_location_id,
            "destinationLocationId":m.destination_location_id
        }
    )
