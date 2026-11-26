from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any, Optional

@dataclass
class SourceReference:
    system: str
    object_type: str
    document_id: str
    item_id: str = ""
    raw_reference: dict[str, Any] = field(default_factory=dict)

@dataclass
class Warehouse:
    warehouse_id: str
    name: str = ""
    site_id: str = ""
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class Zone:
    zone_id: str
    warehouse_id: str
    name: str = ""
    zone_type: str = ""
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class Location:
    location_id: str
    warehouse_id: str
    zone_id: str = ""
    storage_type: str = ""
    aisle: Optional[int] = None
    side: str = ""
    column: Optional[int] = None
    level: Optional[int] = None
    row: Optional[int] = None
    x: Optional[float] = None
    y: Optional[float] = None
    z: Optional[float] = None
    location_type: str = "BIN"
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class Material:
    material_id: str
    description: str = ""
    base_uom: str = ""
    weight: Optional[float] = None
    weight_uom: str = ""
    length: Optional[float] = None
    width: Optional[float] = None
    height: Optional[float] = None
    dimension_uom: str = ""
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class InventoryPosition:
    inventory_id: str
    warehouse_id: str
    material_id: str
    location_id: str
    quantity: float
    uom: str
    stock_status: str = ""
    handling_unit_id: str = ""
    quant_id: str = ""
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class HandlingUnit:
    handling_unit_id: str
    warehouse_id: str
    location_id: str = ""
    hu_type: str = ""
    parent_handling_unit_id: str = ""
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class Resource:
    resource_id: str
    warehouse_id: str
    resource_type: str
    status: str = ""
    current_location_id: str = ""
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class Workstation:
    workstation_id: str
    warehouse_id: str
    zone_id: str = ""
    workstation_type: str = ""
    capacity: Optional[float] = None
    status: str = ""
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class OutboundOrderLine:
    line_id: str
    material_id: str
    quantity: float
    uom: str
    requested_ship_time: Optional[str] = None
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class OutboundOrder:
    outbound_order_id: str
    warehouse_id: str
    status: str
    created_time: Optional[str] = None
    requested_ship_time: Optional[str] = None
    customer_id: str = ""
    ship_to_id: str = ""
    lines: list[OutboundOrderLine] = field(default_factory=list)
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class InboundOrderLine:
    line_id: str
    material_id: str
    quantity: float
    uom: str
    expected_receipt_time: Optional[str] = None
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class InboundOrder:
    inbound_order_id: str
    warehouse_id: str
    status: str
    created_time: Optional[str] = None
    expected_receipt_time: Optional[str] = None
    supplier_id: str = ""
    purchase_order_id: str = ""
    lines: list[InboundOrderLine] = field(default_factory=list)
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class WarehouseOrder:
    warehouse_order_id: str
    warehouse_id: str
    process_type: str
    status: str
    outbound_order_id: str = ""
    inbound_order_id: str = ""
    wave_id: str = ""
    assigned_resource_id: str = ""
    planned_start_time: Optional[str] = None
    planned_end_time: Optional[str] = None
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class WarehouseTask:
    task_id: str
    warehouse_id: str
    task_type: str
    status: str
    material_id: str = ""
    quantity: float = 0.0
    uom: str = ""
    source_location_id: str = ""
    destination_location_id: str = ""
    warehouse_order_id: str = ""
    outbound_order_id: str = ""
    inbound_order_id: str = ""
    handling_unit_id: str = ""
    assigned_resource_id: str = ""
    created_time: Optional[str] = None
    started_time: Optional[str] = None
    confirmed_time: Optional[str] = None
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class Movement:
    movement_id: str
    warehouse_id: str
    task_id: str
    movement_type: str
    source_location_id: str
    destination_location_id: str
    material_id: str = ""
    quantity: float = 0.0
    uom: str = ""
    resource_id: str = ""
    event_time: Optional[str] = None
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class InventoryEvent:
    inventory_event_id: str
    warehouse_id: str
    event_type: str
    material_id: str
    location_id: str
    quantity_delta: float
    uom: str
    task_id: str = ""
    movement_id: str = ""
    event_time: Optional[str] = None
    source: Optional[SourceReference] = None
    extensions: dict[str, Any] = field(default_factory=dict)

@dataclass
class OperationalEvent:
    event_id: str
    event_type: str
    event_time: str
    warehouse_id: str
    object_type: str
    object_id: str
    source_system: str
    correlation: dict[str, str] = field(default_factory=dict)
    payload: dict[str, Any] = field(default_factory=dict)
    extensions: dict[str, Any] = field(default_factory=dict)

def to_dict(obj):
    return asdict(obj)
