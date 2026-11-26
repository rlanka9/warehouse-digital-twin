from dataclasses import dataclass
import re
@dataclass(frozen=True)
class VirtualPosition: zone:str; aisle:int; bay:int; level:int

def parse_bin_name(storage_bin,explicit_zone=""):
    value=(storage_bin or "").strip().upper(); zone=(explicit_zone or "").strip().upper()
    if not zone:
      m=re.match(r"([A-Z]+)",value); zone=m.group(1)[0] if m else "?"
    digits="".join(re.findall(r"\d",value))
    if len(digits)>=6: a,b,l=int(digits[:2]),int(digits[2:4]),int(digits[4:6])
    elif len(digits)>=4: a,b,l=int(digits[:2]),int(digits[2:4]),1
    elif len(digits)>=2: a,b,l=int(digits[:2]),1,1
    else: a=b=l=1
    return VirtualPosition(zone,a,b,l)
