import streamlit as st

TE_ORANGE = "#F28C00"
TE_ORANGE_DARK = "#D97700"
TE_ORANGE_LIGHT = "#FFF3E5"
TE_BG = "#F7F8F9"
TE_CARD = "#FFFFFF"
TE_BORDER = "#D9D9D9"
TE_TEXT = "#223548"
TE_MUTED = "#5B738B"
TE_GREEN = "#107E3E"
TE_AMBER = "#E9730C"
TE_RED = "#BB0000"
TE_BLUE = "#0A6ED1"
TE_TEAL = "#07838F"

FIORI_PALETTE = [
    TE_ORANGE,
    TE_BLUE,
    TE_TEAL,
    TE_GREEN,
    "#925ACE",
    "#E76500",
    "#647987",
]


def apply_fiori_theme():
    st.markdown(
        """
<style>
:root{
  --te-orange:#F28C00;
  --te-orange-dark:#D97700;
  --te-orange-light:#FFF3E5;
  --te-bg:#F7F8F9;
  --te-card:#FFFFFF;
  --te-border:#D9D9D9;
  --te-text:#223548;
  --te-muted:#5B738B;
  --te-green:#107E3E;
  --te-amber:#E9730C;
  --te-red:#BB0000;
  --te-blue:#0A6ED1;
}

/* ------------------------------------------------------------
   Hide native Streamlit chrome
   ------------------------------------------------------------ */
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

html,body{
  margin:0!important;
  padding:0!important;
}

[data-testid="stAppViewContainer"],
[data-testid="stMain"]{
  background:var(--te-bg)!important;
  color:var(--te-text)!important;
  font-family:"72","Segoe UI",Arial,sans-serif!important;
  padding-top:0!important;
  margin-top:0!important;
}

[data-testid="stMainBlockContainer"],
.block-container{
  max-width:1720px!important;
  padding-top:88px!important;
  padding-left:1.45rem!important;
  padding-right:1.45rem!important;
  padding-bottom:2rem!important;
  margin-top:0!important;
}

/* ------------------------------------------------------------
   TE top application header
   ------------------------------------------------------------ */
.te-topbar{
  position:fixed;
  top:0;
  left:0;
  right:0;
  z-index:9999;
  height:76px;
  background:linear-gradient(90deg,#F28C00 0%,#F28C00 78%,#EC8100 100%);
  color:#fff;
  display:flex;
  align-items:center;
  justify-content:space-between;
  box-shadow:0 1px 4px rgba(0,0,0,.12);
  padding:0 28px;
  box-sizing:border-box;
}

.te-topbar-left{
  display:flex;
  align-items:center;
  gap:22px;
  min-width:0;
}

.te-hamburger{
  font-size:26px;
  line-height:1;
  font-weight:300;
  color:#fff!important;
  width:30px;
  text-align:center;
}

.te-brand{
  display:flex;
  align-items:center;
  gap:11px;
  padding-right:22px;
  border-right:1px solid rgba(255,255,255,.42);
}

.te-symbol{
  width:37px;
  display:flex;
  flex-direction:column;
  gap:4px;
}

.te-symbol span{
  display:block;
  height:7px;
  background:#fff;
  border-radius:7px;
}

.te-symbol span:nth-child(1){width:31px;margin-left:6px}
.te-symbol span:nth-child(2){width:37px}
.te-symbol span:nth-child(3){width:27px;margin-left:10px}

.te-wordmark{
  color:#fff!important;
  font-size:34px;
  font-style:italic;
  font-weight:800;
  letter-spacing:-2px;
  line-height:.85;
}

.te-connectivity{
  display:block;
  font-size:9px;
  font-style:italic;
  font-weight:600;
  letter-spacing:0;
  margin-top:3px;
  text-align:center;
}

.te-app-title{
  min-width:0;
}

.te-app-title-main{
  color:#fff!important;
  font-size:22px;
  font-weight:700;
  line-height:1.15;
}

.te-app-title-sub{
  color:#fff!important;
  font-size:13px;
  margin-top:5px;
  opacity:.96;
  white-space:nowrap;
}

.te-topbar-right{
  display:flex;
  align-items:center;
  gap:24px;
  color:#fff!important;
}

.te-header-icon{
  color:#fff!important;
  font-size:24px;
  line-height:1;
}

.te-site-select{
  border:1px solid rgba(255,255,255,.72);
  color:#fff!important;
  background:rgba(255,255,255,.08);
  border-radius:10px;
  padding:9px 15px;
  font-weight:700;
  font-size:14px;
}

/* ------------------------------------------------------------
   Sidebar under TE header
   ------------------------------------------------------------ */
[data-testid="stSidebar"]{
  background:#fff!important;
  border-right:1px solid var(--te-border)!important;
  top:76px!important;
  height:calc(100vh - 76px)!important;
}

[data-testid="stSidebar"] > div:first-child{
  padding-top:.8rem!important;
}

[data-testid="stSidebar"] *{
  color:var(--te-text)!important;
}

[data-testid="stSidebar"] [role="radiogroup"] label{
  padding:.58rem .65rem!important;
  border-radius:.45rem!important;
  margin-bottom:.08rem!important;
  min-height:2.7rem!important;
}

[data-testid="stSidebar"] [role="radiogroup"] label:hover{
  background:#FFF7EE!important;
}

[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){
  background:var(--te-orange-light)!important;
  border-left:4px solid var(--te-orange)!important;
  color:var(--te-orange-dark)!important;
  font-weight:600!important;
}

[data-testid="stSidebar"] input[type="radio"]{
  accent-color:var(--te-orange)!important;
}

/* Hide Streamlit's circle radios to make nav cleaner */
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child{
  display:none!important;
}

/* ------------------------------------------------------------
   Secondary context bar
   ------------------------------------------------------------ */
.te-contextbar{
  display:flex;
  align-items:center;
  justify-content:space-between;
  background:#fff;
  border:1px solid var(--te-border);
  border-radius:.55rem;
  min-height:56px;
  padding:.48rem 1rem;
  margin:0 0 1.05rem 0;
  box-shadow:0 1px 3px rgba(0,0,0,.05);
}

.te-context-left{
  color:var(--te-text)!important;
  font-size:.95rem;
  font-weight:600;
}

.te-dot{
  color:#7A8B99!important;
  margin:0 .55rem;
}

.te-context-right{
  display:flex;
  align-items:center;
  gap:.55rem;
}

.te-pill{
  border:1px solid #F2A74E;
  background:#fff;
  color:#C96700!important;
  padding:.32rem .78rem;
  border-radius:.55rem;
  font-size:.78rem;
  font-weight:700;
}

.te-pill-primary{
  background:var(--te-orange);
  border-color:var(--te-orange);
  color:#fff!important;
  box-shadow:0 2px 5px rgba(242,140,0,.24);
}

/* ------------------------------------------------------------
   General content
   ------------------------------------------------------------ */
[data-testid="stMetric"]{
  background:#fff!important;
  border:1px solid var(--te-border)!important;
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
  color:var(--te-text)!important;
  font-size:1.5rem!important;
  font-weight:600!important;
}

.stPlotlyChart{
  background:#fff!important;
  border:1px solid var(--te-border)!important;
  border-radius:.5rem!important;
  padding:.25rem!important;
}

div[data-testid="stDataFrame"]{
  border:1px solid var(--te-border)!important;
  border-radius:.5rem!important;
  overflow:hidden!important;
  background:#fff!important;
}

div[data-testid="stExpander"]{
  border:1px solid var(--te-border)!important;
  border-radius:.5rem!important;
  background:#fff!important;
}

h1,h2,h3,h4,h5{
  color:var(--te-text)!important;
  font-weight:600!important;
}

h2{font-size:1.55rem!important}
h3{font-size:1.15rem!important}
hr{border-color:#E5E5E5!important}

.fiori-page-title{
  margin:.15rem 0 .85rem 0;
}

.fiori-page-title h1{
  font-size:1.75rem!important;
  margin:0!important;
}

.fiori-page-title p{
  margin:.28rem 0 0!important;
  color:#415A70!important;
}

.fiori-kicker{
  text-transform:uppercase;
  letter-spacing:.05em;
  color:var(--te-orange-dark)!important;
  font-size:.72rem;
  font-weight:700;
}

.fiori-section{
  background:#fff;
  border:1px solid var(--te-border);
  border-radius:.5rem;
  padding:1rem;
  margin:.65rem 0;
}

/* Keep informational callout blue like the TE reference */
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
  width:24px;
  height:24px;
  border-radius:50%;
  background:#0A6ED1;
  color:#fff!important;
  font-weight:700;
  margin-right:.65rem;
}

/* ------------------------------------------------------------
   Confidence table
   ------------------------------------------------------------ */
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

@media(max-width:950px){
  .te-app-title-sub{display:none}
  .te-contextbar{align-items:flex-start;gap:.6rem;flex-direction:column}
  .te-context-right{flex-wrap:wrap}
}
</style>
        """,
        unsafe_allow_html=True,
    )


def render_topbar(
    title="Warehouse Digital Twin",
    subtitle="SAP WM · PA2 Distribution Center · Optimization & Simulation",
):
    st.markdown(
        f"""
<div class="te-topbar">
  <div class="te-topbar-left">
    <div class="te-hamburger">☰</div>
    <div class="te-brand">
      <div class="te-symbol">
        <span></span><span></span><span></span>
      </div>
      <div>
        <div class="te-wordmark">TE</div>
        <span class="te-connectivity">connectivity</span>
      </div>
    </div>
    <div class="te-app-title">
      <div class="te-app-title-main">{title}</div>
      <div class="te-app-title-sub">{subtitle}</div>
    </div>
  </div>
  <div class="te-topbar-right">
    <span class="te-header-icon">⌕</span>
    <span class="te-header-icon">♧</span>
    <span class="te-site-select">PA2⌄</span>
  </div>
</div>
        """,
        unsafe_allow_html=True,
    )


def render_shellbar(
    title="Warehouse Digital Twin",
    subtitle="SAP WM · PA2 Distribution Center",
):
    # Backward-compatible alias used by the existing dashboard.
    render_topbar(title=title, subtitle=subtitle)


def render_contextbar():
    st.markdown(
        """
<div class="te-contextbar">
  <div class="te-context-left">
    SAP WM <span class="te-dot">•</span>
    PA2 Distribution Center <span class="te-dot">•</span>
    Optimization &amp; Simulation
  </div>
  <div class="te-context-right">
    <span class="te-pill">PA2</span>
    <span class="te-pill">SAP WM</span>
    <span class="te-pill te-pill-primary">Digital Twin</span>
  </div>
</div>
        """,
        unsafe_allow_html=True,
    )


def page_title(title, subtitle=None, kicker=None):
    kicker_html = (
        f'<div class="fiori-kicker">{kicker}</div>'
        if kicker else ""
    )
    subtitle_html = f"<p>{subtitle}</p>" if subtitle else ""
    st.markdown(
        f"""
<div class="fiori-page-title">
  {kicker_html}
  <h1>{title}</h1>
  {subtitle_html}
</div>
        """,
        unsafe_allow_html=True,
    )
