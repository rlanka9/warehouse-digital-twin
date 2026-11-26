from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional

@dataclass(frozen=True)
class StorageBin:
    warehouse:str; storage_type:str; storage_bin:str
    storage_section:str=""; picking_area:str=""; zone:str=""
    x:float=0; y:float=0; z:float=0; max_weight:float=0; occupied_weight:float=0
    quant_count:int=0; is_blocked:bool=False

@dataclass(frozen=True)
class Quant:
    warehouse:str; quant:str; material:str; storage_type:str; storage_bin:str
    available_stock:float=0; total_stock:float=0; uom:str=""; weight:float=0
    weight_uom:str=""; storage_unit:str=""; picking_area:str=""; hu_quant_indicator:str=""

@dataclass(frozen=True)
class WarehouseEvent:
    warehouse:str; transfer_order:str; item:str; material:str
    source_type:str; source_bin:str; destination_type:str; destination_bin:str
    quantity:float; uom:str; timestamp:Optional[datetime]; user:str
    quant:str=""; source_storage_unit:str=""; destination_storage_unit:str=""
    handling_unit:str=""; picking_area:str=""; material_description:str=""
    weight:float=0; weight_uom:str=""

@dataclass
class ReplayKPI:
    event_count:int; pick_event_count:int; total_distance_ft:float
    total_travel_seconds:float; total_work_seconds:float
    average_distance_per_pick_ft:float; picks_per_labor_hour:float
    unique_materials:int; unique_source_bins:int
    by_storage_type:dict; by_zone:dict
    def to_dict(self): return asdict(self)
