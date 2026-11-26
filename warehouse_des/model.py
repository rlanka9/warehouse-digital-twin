from dataclasses import dataclass,field
@dataclass
class Entity:
    id:str
    attributes:dict=field(default_factory=dict)
    current_location:str|None=None
    created_at:float=0.
    completed_at:float|None=None
