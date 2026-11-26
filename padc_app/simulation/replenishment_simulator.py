from __future__ import annotations
from collections import defaultdict
import networkx as nx


class ReplenishmentSimulator:
    def __init__(self,graph,warehouse):
        self.graph=graph; self.warehouse=warehouse
        self.routing=nx.subgraph_view(graph,filter_edge=lambda s,t: bool(graph.edges[s,t].get("walkable",True)))
        self.cache={}
    def distance(self,a,b):
        key=tuple(sorted((a,b)))
        if key not in self.cache: self.cache[key]=float(nx.shortest_path_length(self.routing,a,b,weight="distance_ft"))
        return self.cache[key]
    def simulate(self,events,plan,reorder_fraction=.25):
        recs={str(r["material"]):r for r in plan.get("recommendations",[])}
        demand=defaultdict(lambda:defaultdict(float)); history=defaultdict(set)
        for e in events:
            if e.material not in recs or e.timestamp is None: continue
            demand[e.material][e.timestamp.date()]+=max(float(e.quantity or 0),0.0); history[e.material].add((e.source_type,e.source_bin))
        rows=[]; total_repl=0; total_travel=0.0
        for material,r in recs.items():
            cap=float(r.get("proposed_forward_qty",0) or 0)
            if cap<=0: continue
            target=f"BIN::{self.warehouse}::{r['target_storage_type']}::{r['target_storage_bin']}"
            reserve=[]
            for st,bin_ in history[material]:
                node=f"BIN::{self.warehouse}::{st}::{bin_}"
                if node in self.routing:
                    try: reserve.append(self.distance(node,target))
                    except nx.NetworkXNoPath: pass
            reserve_distance=min(reserve) if reserve else None
            reorder=cap*reorder_fraction; on_hand=cap; repl=0; replen_qty=travel=0.0; stockout_days=0
            for day in sorted(demand[material]):
                qty=demand[material][day]
                if qty>on_hand: stockout_days+=1
                on_hand=max(on_hand-qty,0)
                if on_hand<=reorder:
                    q=cap-on_hand
                    if q>0:
                        repl+=1; replen_qty+=q; on_hand=cap
                        if reserve_distance is not None: travel+=reserve_distance
            total_repl+=repl; total_travel+=travel
            rows.append({"material":material,"forward_capacity_qty":round(cap,3),"reorder_point_qty":round(reorder,3),"replenishment_count":repl,
                         "replenished_qty":round(replen_qty,3),"reserve_to_forward_distance_ft":round(reserve_distance,2) if reserve_distance is not None else None,
                         "replenishment_travel_ft":round(travel,2),"stockout_days":stockout_days})
        rows.sort(key=lambda r:r["replenishment_travel_ft"],reverse=True)
        summary={"materials_simulated":len(rows),"reorder_fraction":reorder_fraction,"total_replenishments":total_repl,"total_replenishment_travel_ft":round(total_travel,2),
                 "materials_with_stockout_days":sum(1 for r in rows if r["stockout_days"]>0),
                 "note":"Historical source bins are provisional reserve candidates until reserve/forward relationships are validated."}
        return rows,summary
