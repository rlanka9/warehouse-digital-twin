import copy,yaml
from pathlib import Path
def merge(a,b):
    r=copy.deepcopy(a)
    for k,v in (b or {}).items(): r[k]=merge(r[k],v) if isinstance(v,dict) and isinstance(r.get(k),dict) else copy.deepcopy(v)
    return r
def load_scenario(path):
    p=Path(path); raw=yaml.safe_load(p.read_text(encoding="utf-8"))
    if "extends" not in raw:return raw
    base=load_scenario((p.parent/raw["extends"]).resolve()); child=dict(raw); child.pop("extends"); return merge(base,child)
