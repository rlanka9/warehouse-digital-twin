import streamlit as st

SAP_BLUE="#0A6ED1"
SAP_BLUE_DARK="#0854A0"
SAP_BG="#F5F6F7"
SAP_CARD="#FFFFFF"
SAP_BORDER="#D9D9D9"
SAP_TEXT="#223548"
SAP_MUTED="#5B738B"
SAP_GREEN="#107E3E"
SAP_ORANGE="#E9730C"
SAP_RED="#BB0000"
SAP_TEAL="#07838F"

FIORI_PALETTE=[SAP_BLUE,SAP_TEAL,SAP_GREEN,SAP_ORANGE,"#925ACE","#E76500","#647987"]

def apply_fiori_theme():
    st.markdown("""
<style>
:root{
  --sap-blue:#0A6ED1;
  --sap-blue-dark:#0854A0;
  --sap-bg:#F5F6F7;
  --sap-card:#FFFFFF;
  --sap-border:#D9D9D9;
  --sap-text:#223548;
  --sap-muted:#5B738B;
}

/* Remove Streamlit's own top header/toolbar entirely */
header[data-testid="stHeader"],
[data-testid="stHeader"],
[data-testid="stToolbar"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"],
[data-testid="stMainMenu"],
#MainMenu,
footer{
  display:none!important;
  visibility:hidden!important;
  height:0!important;
  min-height:0!important;
  max-height:0!important;
  padding:0!important;
  margin:0!important;
}

/* Remove reserved top whitespace */
html,body{
  margin:0!important;
  padding:0!important;
}
[data-testid="stAppViewContainer"],
[data-testid="stMain"]{
  padding-top:0!important;
  margin-top:0!important;
  background:var(--sap-bg)!important;
  color:var(--sap-text)!important;
  font-family:"72","Segoe UI",Arial,sans-serif!important;
}
[data-testid="stMainBlockContainer"],
.block-container{
  max-width:1720px!important;
  padding-top:.55rem!important;
  padding-left:1.35rem!important;
  padding-right:1.35rem!important;
  padding-bottom:2rem!important;
  margin-top:0!important;
}

/* Sidebar */
[data-testid="stSidebar"]{
  background:#fff!important;
  border-right:1px solid var(--sap-border)!important;
  top:0!important;
  height:100vh!important;
}
[data-testid="stSidebar"] > div:first-child{
  padding-top:.75rem!important;
}
[data-testid="stSidebar"] *{
  color:var(--sap-text)!important;
}
[data-testid="stSidebar"] [role="radiogroup"] label{
  padding:.52rem .6rem!important;
  border-radius:.4rem!important;
  margin-bottom:.08rem!important;
  min-height:2.55rem!important;
}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{
  background:#EAF3FC!important;
}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){
  background:#EAF3FC!important;
  border-left:3px solid var(--sap-blue)!important;
}
[data-testid="stSidebar"] input[type="radio"]{
  accent-color:var(--sap-blue)!important;
}

/* Custom Fiori shell becomes the actual app header */
.sap-shellbar{
  position:relative;
  z-index:20;
  display:flex;
  align-items:center;
  justify-content:space-between;
  background:#fff;
  border:1px solid var(--sap-border);
  border-radius:.5rem;
  min-height:58px;
  padding:.55rem 1rem;
  margin:0 0 1.05rem 0;
  box-shadow:0 1px 3px rgba(0,0,0,.06);
}
.sap-brand{
  display:flex;
  align-items:center;
  gap:.8rem;
  min-width:0;
}
.sap-logo{
  display:inline-flex;
  align-items:center;
  justify-content:center;
  background:linear-gradient(135deg,#1B90FF,#0064B0);
  color:#fff!important;
  font-weight:800;
  font-style:italic;
  letter-spacing:-.04em;
  height:30px;
  min-width:54px;
  padding:0 .45rem;
  line-height:30px;
  clip-path:polygon(0 0,100% 0,82% 100%,0 100%);
  flex:0 0 auto;
  position:static;
  transform:none;
}
.sap-title{
  color:#223548!important;
  font-size:1.1rem;
  font-weight:600;
  white-space:nowrap;
}
.sap-subtitle{
  color:#4D6275!important;
  font-size:.83rem;
  white-space:nowrap;
  overflow:hidden;
  text-overflow:ellipsis;
}
.sap-context{
  display:flex;
  align-items:center;
  gap:.45rem;
  flex-wrap:wrap;
  justify-content:flex-end;
}
.sap-pill{
  border:1px solid #A6CEF0;
  background:#EFF7FF;
  color:#0854A0!important;
  padding:.24rem .62rem;
  border-radius:1rem;
  font-size:.75rem;
  font-weight:600;
}

/* General Fiori content */
[data-testid="stMetric"]{
  background:#fff!important;
  border:1px solid var(--sap-border)!important;
  border-radius:.5rem!important;
  padding:.85rem 1rem!important;
  box-shadow:0 1px 2px rgba(0,0,0,.05)!important;
  min-height:100px!important;
}
[data-testid="stMetricLabel"]{
  color:#6A6D70!important;
  font-size:.78rem!important;
  font-weight:600!important;
}
[data-testid="stMetricValue"]{
  color:#223548!important;
  font-size:1.5rem!important;
  font-weight:600!important;
}
.stPlotlyChart{
  background:#fff!important;
  border:1px solid var(--sap-border)!important;
  border-radius:.5rem!important;
  padding:.25rem!important;
}
div[data-testid="stDataFrame"]{
  border:1px solid var(--sap-border)!important;
  border-radius:.5rem!important;
  overflow:hidden!important;
  background:#fff!important;
}
div[data-testid="stExpander"]{
  border:1px solid var(--sap-border)!important;
  border-radius:.5rem!important;
  background:#fff!important;
}
h1,h2,h3,h4,h5{
  color:#223548!important;
  font-weight:600!important;
}
h2{font-size:1.55rem!important}
h3{font-size:1.15rem!important}
hr{border-color:#E5E5E5!important}

.fiori-page-title{margin:.15rem 0 .85rem 0}
.fiori-page-title h1{font-size:1.7rem!important;margin:0!important}
.fiori-page-title p{margin:.28rem 0 0!important;color:#415A70!important}
.fiori-kicker{
  text-transform:uppercase;
  letter-spacing:.05em;
  color:var(--sap-blue)!important;
  font-size:.72rem;
  font-weight:700;
}
.fiori-section{
  background:#fff;
  border:1px solid var(--sap-border);
  border-radius:.5rem;
  padding:1rem;
  margin:.65rem 0;
}
.fiori-info{
  background:#F5FAFF;
  border:1px solid #A6CEF0;
  border-radius:.5rem;
  padding:1rem 1.1rem;
  margin-top:1rem;
  color:#354A5F!important;
}
.fiori-info-icon{
  display:inline-flex;
  align-items:center;
  justify-content:center;
  width:24px;height:24px;
  border-radius:50%;
  background:#0A6ED1;
  color:#fff!important;
  font-weight:700;
  margin-right:.65rem;
}

/* Confidence table */
.conf-table-wrap{
  background:#fff;
  border:1px solid #D9D9D9;
  border-radius:.55rem;
  overflow:hidden;
  box-shadow:0 1px 2px rgba(0,0,0,.04);
}
.conf-table{
  width:100%;
  border-collapse:collapse;
  font-size:.93rem;
}
.conf-table th{
  text-align:left;
  padding:.78rem 1rem;
  background:#FAFAFA;
  color:#4D6275;
  font-weight:500;
  border-bottom:1px solid #D9D9D9;
}
.conf-table td{
  padding:.72rem 1rem;
  border-bottom:1px solid #E5E5E5;
  color:#223548;
}
.conf-table tr:last-child td{border-bottom:none}
.conf-table td+td,.conf-table th+th{border-left:1px solid #E5E5E5}
.status-pill{
  display:inline-flex;
  align-items:center;
  gap:.32rem;
  border-radius:.55rem;
  padding:.18rem .55rem;
  font-size:.82rem;
  font-weight:600;
}
.status-high{
  color:#107E3E!important;
  background:#EEF8F1;
  border:1px solid #B9DFC5;
}
.status-medium{
  color:#B65B00!important;
  background:#FFF8E8;
  border:1px solid #F4CF8B;
}
.status-low{
  color:#C23800!important;
  background:#FFF1EC;
  border:1px solid #F1B59F;
}
.status-high::before{content:"⌃";font-weight:700}
.status-medium::before{content:"–";font-weight:700}
.status-low::before{content:"⌄";font-weight:700}

@media (max-width:900px){
  .sap-shellbar{
    align-items:flex-start;
    gap:.5rem;
    flex-direction:column;
  }
  .sap-subtitle{white-space:normal}
  .sap-context{justify-content:flex-start}
}
</style>
""", unsafe_allow_html=True)

def render_shellbar(title="Warehouse Digital Twin",subtitle="SAP WM · PA2 Distribution Center"):
    st.markdown(f"""
<div class="sap-shellbar">
  <div class="sap-brand">
    <div class="sap-logo">SAP</div>
    <div>
      <div class="sap-title">{title}</div>
      <div class="sap-subtitle">{subtitle}</div>
    </div>
  </div>
  <div class="sap-context">
    <span class="sap-pill">PA2</span>
    <span class="sap-pill">SAP WM</span>
    <span class="sap-pill">Digital Twin</span>
  </div>
</div>
""", unsafe_allow_html=True)

def page_title(title,subtitle=None,kicker=None):
    kicker_html=f'<div class="fiori-kicker">{kicker}</div>' if kicker else ""
    subtitle_html=f"<p>{subtitle}</p>" if subtitle else ""
    st.markdown(f"""
<div class="fiori-page-title">
  {kicker_html}
  <h1>{title}</h1>
  {subtitle_html}
</div>
""", unsafe_allow_html=True)
