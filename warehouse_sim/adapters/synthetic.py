from warehouse_sim.domain.models import PickTask, PickingResource
from warehouse_sim.routing.router import DistanceRouter

LOCATIONS = {
    "PICKERS": (90, 70),
    "W074505": (340, 155),
    "W071205": (340, 245),
    "W060508": (500, 165),
    "W061808": (500, 265),
    "E031204": (690, 165),
    "PACK": (835, 330),
}

def demo_resources(count=3):
    base=[
        PickingResource("P01","FL01",efficiency=1.00),
        PickingResource("P02","FL02",efficiency=.90),
        PickingResource("P03","FL03",efficiency=.95),
        PickingResource("P04","FL04",efficiency=.85),
    ]
    return base[:max(1,min(count,len(base)))]

def demo_tasks():
    # Deliberately includes two W07 tasks so aisle-capacity behavior can be seen.
    return [
        PickTask("TO-001","D-001","W074505","W07",material="MAT-A",release_time=0.00),
        PickTask("TO-002","D-002","W071205","W07",material="MAT-B",release_time=0.15),
        PickTask("TO-003","D-003","W060508","W06",material="MAT-C",release_time=0.30),
        PickTask("TO-004","D-004","E031204","E03",material="MAT-D",release_time=1.10),
        PickTask("TO-005","D-005","W061808","W06",material="MAT-E",release_time=1.40),
        PickTask("TO-006","D-006","W074505","W07",material="MAT-F",release_time=1.80),
    ]

def demo_router():
    # Synthetic distances are explicit simulation inputs. Browser coordinates are only rendering geometry.
    distances={
        "PICKERS->W074505":300,"PICKERS->W071205":260,"PICKERS->W060508":220,"PICKERS->W061808":250,"PICKERS->E031204":360,
        "W074505->PACK":180,"W071205->PACK":200,"W060508->PACK":160,"W061808->PACK":175,"E031204->PACK":130,
        "PACK->W074505":180,"PACK->W071205":200,"PACK->W060508":160,"PACK->W061808":175,"PACK->E031204":130,
        "PACK->PICKERS":100,
    }
    return DistanceRouter(distances)
