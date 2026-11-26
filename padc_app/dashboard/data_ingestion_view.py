from __future__ import annotations
from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

TABLE_INFO={
"LTAK":("Transfer Order Header","Movement type / TO date / historical activity"),
"LTAP":("Transfer Order Item","Source/destination bins, material and movement detail"),
"LAGP":("Storage Bin Master","Warehouse bin structure and storage-type coverage"),
"LQUA":("Quants","Inventory/material position by storage bin"),
"T301":("Storage Types","SAP WM storage-type definitions"),
}

@st.cache_data(show_spinner=False)
def _read(path):
    return pd.read_csv(path,dtype=str,keep_default_na=False,low_memory=False)

def _find(raw,name):
    p=raw/f"{name}.csv"
    return p if p.exists() else None

def _date_range(df):
    for c in ["BDATU","CONF_DATE","CONFDATE","QDATU","DATUM","DATE"]:
        if c in df.columns:
            s=df[c].astype(str).str.strip()
            d=pd.to_datetime(s,errors="coerce",format="%Y%m%d")
            if d.notna().sum()==0:
                d=pd.to_datetime(s,errors="coerce")
            d=d.dropna()
            if len(d):
                return d.min().date().isoformat(),d.max().date().isoformat()
    return "—","—"

def _quality(df,fields):
    rows=[]
    for f in fields:
        if f not in df.columns:
            continue
        s=df[f].astype(str).str.strip()
        blank=(s.eq("")|s.str.lower().isin(["nan","none","null"])).sum()
        rows.append({
            "Field":f,
            "Rows":len(df),
            "Blank":int(blank),
            "Populated %":round(100*(len(df)-blank)/len(df),2) if len(df) else 0,
            "Unique":int(s[s.ne("")].nunique())
        })
    return pd.DataFrame(rows)

def _get_loaded(loaded, name, path):
    df = loaded.get(name)
    if df is None:
        df = _read(str(path))
        loaded[name] = df
    return df

def render_data_ingestion(root: Path):
    st.markdown("## SAP WM Data Ingestion")
    st.caption("Actual SAP WM extracts feeding the PA2 digital twin and simulation pipeline.")

    raw=root/"raw"
    if not raw.exists():
        st.warning(f"Raw folder not found: {raw}")
        return

    files={n:_find(raw,n) for n in TABLE_INFO}
    available={n:p for n,p in files.items() if p}
    loaded={}

    st.markdown("### Data Flow")
    st.markdown("""<div style="background:#0e1a28;border:1px solid #26384b;border-radius:12px;padding:18px;color:#e5edf5">
    <b>SAP WM</b> → pyRFC / RFC_READ_TABLE2 → CSV Staging → Enrichment / Profiling → Digital Twin / Simulation
    </div>""",unsafe_allow_html=True)

    st.markdown("### SAP Sources")
    cols=st.columns(5)
    for i,name in enumerate(["LTAK","LTAP","LAGP","LQUA","T301"]):
        with cols[i]:
            p=files[name]
            if p:
                df=_read(str(p))
                loaded[name]=df
                d1,d2=_date_range(df)
                st.metric(name,f"{len(df):,} rows")
                st.caption(TABLE_INFO[name][0])
                if d1!="—":
                    st.caption(f"{d1} → {d2}")
            else:
                st.metric(name,"Not loaded")
                st.caption(TABLE_INFO[name][0])

    if not available:
        st.info("No SAP WM CSV extracts found.")
        return

    st.markdown("### Explore SAP Extract")
    a,b=st.columns([1.5,1])
    table=a.selectbox("SAP Table",list(available),format_func=lambda n:f"{n} — {TABLE_INFO[n][0]}")
    preview=b.selectbox("Preview rows",[10,25,50,100],index=1)

    df = _get_loaded(loaded, table, available[table])

    d1,d2=_date_range(df)
    c1,c2,c3,c4=st.columns(4)
    c1.metric("Rows",f"{len(df):,}")
    c2.metric("Columns",f"{len(df.columns):,}")
    c3.metric("Date From",d1)
    c4.metric("Date To",d2)

    st.info(f"**{table}: {TABLE_INFO[table][1]}**")

    with st.expander("Column list"):
        st.code(", ".join(df.columns))

    st.dataframe(df.head(preview),use_container_width=True,hide_index=True)

    st.markdown("### Ingestion Analytics")
    left,right=st.columns(2)

    if files["LTAK"]:
        ltak = _get_loaded(loaded, "LTAK", files["LTAK"])
        with left:
            st.markdown("#### WM Movement Types")
            if "BWLVS" in ltak.columns:
                x=(
                    ltak["BWLVS"]
                    .astype(str)
                    .str.strip()
                    .replace("","Blank")
                    .value_counts()
                    .head(15)
                    .rename_axis("Movement Type")
                    .reset_index(name="Count")
                )
                st.plotly_chart(
                    px.bar(x.iloc[::-1],x="Count",y="Movement Type",orientation="h"),
                    use_container_width=True
                )
            else:
                st.info("BWLVS not present in LTAK.")

    if files["LAGP"]:
        lagp = _get_loaded(loaded, "LAGP", files["LAGP"])
        with right:
            st.markdown("#### Bin Count by Storage Type")
            tc=next((c for c in ["LGTYP","storage_type","Typ"] if c in lagp.columns),None)
            if tc:
                x=(
                    lagp[tc]
                    .astype(str)
                    .str.strip()
                    .replace("","Blank")
                    .value_counts()
                    .head(20)
                    .rename_axis("Storage Type")
                    .reset_index(name="Bins")
                )
                st.plotly_chart(
                    px.bar(x,x="Storage Type",y="Bins"),
                    use_container_width=True
                )
            else:
                st.info("Storage type field not found in LAGP.")

    st.markdown("### Data Quality / Readiness")
    qt=st.selectbox("Check key fields for",list(available),key="ingestion_quality_table")
    qdf = _get_loaded(loaded, qt, available[qt])

    keys={
        "LTAK":["LGNUM","TANUM","BWLVS","BDATU"],
        "LTAP":["LGNUM","TANUM","TAPOS","MATNR","VLTYP","VLPLA","NLTYP","NLPLA"],
        "LAGP":["LGNUM","LGTYP","LGPLA"],
        "LQUA":["LGNUM","LQNUM","MATNR","LGTYP","LGPLA"],
        "T301":["LGNUM","LGTYP"]
    }

    q=_quality(qdf,keys[qt])
    if len(q):
        st.dataframe(q,use_container_width=True,hide_index=True)
    else:
        st.info("Expected SAP key fields were not found under their standard names.")

    st.markdown("### What Flows into the Digital Twin")
    lineage=pd.DataFrame([
        ["Historical Demand","LTAK + LTAP","Transfer orders / pick movements","Historical replay, routing, workload simulation"],
        ["Warehouse Structure","LAGP","Storage type + storage bin","Bin parser, graph and 3D rack model"],
        ["Inventory Position","LQUA","Material + bin + storage unit","Slotting / replenishment context"],
        ["Storage Semantics","T301","Storage type definitions","Carton / pallet / mezzanine / shipping interpretation"],
    ],columns=["Twin Domain","SAP Source","Key Data","Digital Twin Usage"])

    st.dataframe(lineage,use_container_width=True,hide_index=True)
