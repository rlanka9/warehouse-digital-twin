from padc_app.spatial.bin_parser import parse_bin_name
class TravelModel:
 def __init__(self,cfg):
  self.c=cfg; self.mode=cfg.get("mode","discrete_order_picking"); self.z=cfg.get("zone_distance_ft",{}).get(self.mode,{})
 def distance_to_pack(self,node=None,bin_name=""):
  if node and any(abs(v)>0 for v in (node.x,node.y,node.z)): return abs(node.x)+abs(node.y)+abs(node.z)
  p=parse_bin_name(node.storage_bin if node else bin_name,node.zone if node else "")
  return float(self.z.get(p.zone,self.z.get("default",self.c.get("unknown_bin_distance_ft",200))))+max(p.aisle-1,0)*float(self.c.get("aisle_spacing_ft",12))+max(p.bay-1,0)*float(self.c.get("bay_spacing_ft",4))+max(p.level-1,0)*float(self.c.get("level_penalty_ft",2))
