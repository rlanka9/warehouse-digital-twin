
from dataclasses import dataclass, field

@dataclass
class Actor:
    id: str
    kind: str="PICKER"

@dataclass
class StorageAisle:
    id: str
    zone: str
    number: int
    occupant: str|None=None
    queue: list=field(default_factory=list)
    passing_allowed: bool=False
    def request(self, actor_id):
        if self.occupant in (None,actor_id):
            self.occupant=actor_id; return True
        if actor_id not in self.queue: self.queue.append(actor_id)
        return False
    def release(self,actor_id):
        if self.occupant==actor_id: self.occupant=None
        return self.queue.pop(0) if self.queue else None

@dataclass
class DirectionalLane:
    id: str
    direction: str
    capacity: int=5
    occupants: list=field(default_factory=list)
    def enter(self, actor):
        if actor.id in self.occupants: return True
        if len(self.occupants)>=self.capacity: return False
        self.occupants.append(actor.id); return True
    def leave(self,actor_id):
        if actor_id in self.occupants:self.occupants.remove(actor_id)

@dataclass
class TwoWayCorridor:
    id: str
    forward: DirectionalLane
    reverse: DirectionalLane

class PA2OperationalTraffic:
    def __init__(self):
        self.aisles={}
        for zone,nums in {"E":range(0,9),"W":range(1,14),"P":range(1,10),"R":range(1,9)}.items():
            for num in nums:
                aid=f"{zone}{num:02d}"
                self.aisles[aid]=StorageAisle(aid,zone,num)
        self.corridors={
          "EW_MAIN":TwoWayCorridor("EW_MAIN",DirectionalLane("EW_E","EAST"),DirectionalLane("EW_W","WEST")),
          "CENTER_NS":TwoWayCorridor("CENTER_NS",DirectionalLane("C_S","SOUTH",4),DirectionalLane("C_N","NORTH",4)),
          "PACK_LINK":TwoWayCorridor("PACK_LINK",DirectionalLane("P_E","EAST",4),DirectionalLane("P_W","WEST",4))}
    def request_aisle(self,aid,actor): return self.aisles[aid].request(actor)
    def release_aisle(self,aid,actor): return self.aisles[aid].release(actor)

@dataclass
class AisleConnector:
    id: str
    aisle_id: str
    occupant: str|None=None
    queue: list=field(default_factory=list)
    def request(self, actor_id):
        if self.occupant in (None, actor_id): self.occupant=actor_id; return True
        if actor_id not in self.queue: self.queue.append(actor_id)
        return False
    def release(self, actor_id):
        if self.occupant==actor_id: self.occupant=None
        return self.queue.pop(0) if self.queue else None

def bin_column_from_bin(storage_bin: str):
    import re
    m=re.search(r"([A-Za-z])(\d{2})(\d{2})(\d{2})$", str(storage_bin).strip())
    return int(m.group(3)) if m else 50

def aisle_depth_fraction(storage_bin: str):
    col=bin_column_from_bin(storage_bin)
    return max(0.08,min(0.96,(col-1)/98.0))
