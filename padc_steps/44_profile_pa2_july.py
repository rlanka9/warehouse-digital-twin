from pathlib import Path
from collections import defaultdict
import argparse,json,re,sys
import pandas as pd

EXT={".xlsx",".xls",".csv"}
ALIASES={"Delivery":"VBELN","Item":"POSNR","Delivery Type":"LFART","Material":"MATNR","Plant":"WERKS",
"Storage Location":"LGORT","Act. Gds Mvmnt Date":"WADAT_IST","Actual Goods Movement Date":"WADAT_IST",
"Delivery quantity":"LFIMG","Actual delivery qty":"LGMNG","Originating document":"VGBEL",
"Reference document":"VGBEL_REF","Reference item":"VGPOS_REF","SD document categ.":"VGTYP",
"Warehouse No.":"LGNUM","Warehouse No":"LGNUM","Storage Type":"LGTYP","Storage Bin":"LGPLA",
"Quant":"LQNUM","Batch":"CHARG","Transfer Order":"TANUM","Transfer order":"TANUM",
"Transfer order item":"TAPOS","Confirmation date":"QDATU","Confirmation time":"QZEIT",
"Source Storage Type":"VLTYP","Source Storage Bin":"VLPLA",
"Destination Storage Type":"NLTYP","Destination Storage Bin":"NLPLA"}

TABLES=["LAGP","LQUA","LTAK","LTAP","MARA","MARM","MLGN","MLGT","T300","T301","MCHA","MCH1","MCHB","LEIN",
"MKPF","MSEG","VBFA","EKKO","EKPO","VBAK","VBAP"]

def clean(s): return s.fillna("").astype(str).str.strip()
def vals(d,c):
    if d.empty or c not in d:return set()
    s=clean(d[c]);return set(s[s!=""].unique())
def pct(a,b):return round(100*a/b,2) if b else 0
def norm(d):
    d=d.copy();out=[];seen=defaultdict(int)
    for raw in map(lambda x:str(x).strip(),d.columns):
        base=re.sub(r"\.\d+$","",raw);c=ALIASES.get(raw,ALIASES.get(base,raw));seen[c]+=1
        out.append(c if seen[c]==1 else f"{c}__{seen[c]}")
    d.columns=out;return d
def detect(p):
    u=p.stem.upper()
    if re.match(r"^INBOUND[_ \-]?DELIVER",u):return "INBOUND_DELIVERY"
    if re.match(r"^OUTBOUND[_ \-]?DELIVER",u):return "OUTBOUND_DELIVERY"
    if re.match(r"^(LIKP[_ \-]?LIPS|LIPS[_ \-]?LIKP)",u):return "LIKP_LIPS"
    for t in TABLES:
        if re.match(rf"^{t}(?:_| |\-|$)",u):return t
def read(p):
    if p.suffix.lower()==".csv":return norm(pd.read_csv(p,dtype=str,keep_default_na=False,low_memory=False))
    frames=[]
    x=pd.ExcelFile(p)
    for sh in x.sheet_names:
        d=pd.read_excel(p,sheet_name=sh,dtype=str).fillna("")
        if not d.empty:d=norm(d);d["_source_sheet"]=sh;frames.append(d)
    return pd.concat(frames,ignore_index=True,sort=False) if frames else pd.DataFrame()
def discover(root):
    by=defaultdict(list)
    for p in root.rglob("*"):
        if p.is_file() and p.suffix.lower() in EXT:
            s=detect(p)
            if s:by[s].append(p)
    out=[]
    for s,ps in by.items():
        final=[p for p in ps if "_staging" not in p.stem.lower()]
        for p in final or ps:out.append((s,p))
    return sorted(out,key=lambda x:(x[0],str(x[1]).lower()))
def load(root):
    groups=defaultdict(list);log=[]
    for s,p in discover(root):
        try:
            d=read(p)
            if not d.empty:d["_source_file"]=str(p.relative_to(root));groups[s].append(d)
            log.append({"source":s,"file":str(p.relative_to(root)),"status":"OK" if not d.empty else "EMPTY","rows":len(d)})
        except Exception as e:log.append({"source":s,"file":str(p.relative_to(root)),"status":"ERROR","rows":0,"error":str(e)})
    return {s:pd.concat(fs,ignore_index=True,sort=False) for s,fs in groups.items()},log
def nsum(d,c):
    if c not in d:return None
    s=pd.to_numeric(clean(d[c]).str.replace(",","",regex=False),errors="coerce")
    return float(s.sum()) if s.notna().any() else None
def proc(d,flow):
    if d.empty:return {}
    return {"flow":flow,"rows":len(d),"deliveries":len(vals(d,"VBELN")),"items":len(d),
    "materials":len(vals(d,"MATNR")),"delivery_types":len(vals(d,"LFART")),"plants":len(vals(d,"WERKS")),
    "storage_locations":len(vals(d,"LGORT")),"reference_documents":len(vals(d,"VGBEL")|vals(d,"VGBEL_REF")),
    "goods_movement_dates":len(vals(d,"WADAT_IST")),"delivery_qty_sum":nsum(d,"LFIMG"),"actual_qty_sum":nsum(d,"LGMNG")}
def delivery_rows(d,flow):
    if d.empty or "VBELN" not in d:return []
    out=[]
    for v,g in d.groupby("VBELN",dropna=False):
        if not str(v).strip():continue
        out.append({"flow":flow,"delivery":v,"items":len(g),"materials":len(vals(g,"MATNR")),
        "delivery_types":",".join(sorted(vals(g,"LFART"))),"plants":",".join(sorted(vals(g,"WERKS"))),
        "gm_dates":",".join(sorted(vals(g,"WADAT_IST"))),"reference_documents":len(vals(g,"VGBEL")|vals(g,"VGBEL_REF")),
        "delivery_qty_sum":nsum(g,"LFIMG"),"actual_qty_sum":nsum(g,"LGMNG")})
    return out
def run(raw,out):
    out.mkdir(parents=True,exist_ok=True);sources,log=load(raw)
    pd.DataFrame(log).to_csv(out/"file_read_log.csv",index=False)
    pd.DataFrame([{"source":s,"rows":len(d),"columns":len(d.columns),"materials":len(vals(d,"MATNR")),
    "deliveries":len(vals(d,"VBELN")),"transfer_orders":len(vals(d,"TANUM")),"quants":len(vals(d,"LQNUM"))}
    for s,d in sources.items()]).to_csv(out/"source_profile.csv",index=False)
    inbound=sources.get("INBOUND_DELIVERY",pd.DataFrame());outbound=sources.get("OUTBOUND_DELIVERY",pd.DataFrame())
    pd.DataFrame([x for x in [proc(inbound,"INBOUND"),proc(outbound,"OUTBOUND")] if x]).to_csv(out/"inbound_outbound_profile.csv",index=False)
    pd.DataFrame(delivery_rows(inbound,"INBOUND")+delivery_rows(outbound,"OUTBOUND")).to_csv(out/"delivery_profile.csv",index=False)
    workload=[]
    for flow,d in [("INBOUND",inbound),("OUTBOUND",outbound)]:
        if not d.empty:
            nd=len(vals(d,"VBELN"));workload.append({"flow":flow,"deliveries":nd,"items":len(d),"materials":len(vals(d,"MATNR")),
            "avg_items_per_delivery":round(len(d)/nd,2) if nd else 0,"delivery_qty_sum":nsum(d,"LFIMG"),"actual_qty_sum":nsum(d,"LGMNG")})
    pd.DataFrame(workload).to_csv(out/"process_workload_profile.csv",index=False)
    mara=vals(sources.get("MARA",pd.DataFrame()),"MATNR");lqua=vals(sources.get("LQUA",pd.DataFrame()),"MATNR")
    ltap=vals(sources.get("LTAP",pd.DataFrame()),"MATNR");im=vals(inbound,"MATNR");om=vals(outbound,"MATNR")
    universe=sorted(lqua|ltap|im|om);u=[]
    for m in universe:u.append({"MATNR":m,"current_inventory":m in lqua,"execution":m in ltap,"inbound":m in im,"outbound":m in om,
    "has_MARA":m in mara,"has_MARM":m in vals(sources.get("MARM",pd.DataFrame()),"MATNR"),"has_MLGN":m in vals(sources.get("MLGN",pd.DataFrame()),"MATNR"),
    "has_MLGT":m in vals(sources.get("MLGT",pd.DataFrame()),"MATNR")})
    pd.DataFrame(u).to_csv(out/"material_universe_profile.csv",index=False)
    rel=[]
    def add(label,c,p):
        if c:
            n=len(c&p);rel.append({"relationship":label,"child_distinct":len(c),"matched":n,"unmatched":len(c)-n,"match_pct":pct(n,len(c))})
    add("Inbound MATNR -> MARA",im,mara);add("Outbound MATNR -> MARA",om,mara);add("LQUA MATNR -> MARA",lqua,mara);add("LTAP MATNR -> MARA",ltap,mara)
    add("LQUA bin -> LAGP bin",vals(sources.get("LQUA",pd.DataFrame()),"LGPLA"),vals(sources.get("LAGP",pd.DataFrame()),"LGPLA"))
    add("LTAP TANUM -> LTAK TANUM",vals(sources.get("LTAP",pd.DataFrame()),"TANUM"),vals(sources.get("LTAK",pd.DataFrame()),"TANUM"))
    pd.DataFrame(rel).to_csv(out/"relationship_quality.csv",index=False)
    summary={"warehouse":"PA2","period":"July 2026","sources_loaded":sorted(sources),"source_rows":{s:len(d) for s,d in sources.items()},
    "material_universe_count":len(universe),"inbound":proc(inbound,"INBOUND"),"outbound":proc(outbound,"OUTBOUND"),
    "read_errors":sum(x["status"]=="ERROR" for x in log)}
    (out/"production_profile_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))
def main():
    p=argparse.ArgumentParser();p.add_argument("--raw-root",default=r"data\SAP");p.add_argument("--output-dir",default=r"work\PA2\production\profile")
    a=p.parse_args();raw=Path(a.raw_root)
    if not raw.exists():sys.exit(f"Raw SAP folder not found: {raw}")
    run(raw,Path(a.output_dir))
if __name__=="__main__":main()
