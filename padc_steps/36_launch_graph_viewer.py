from pathlib import Path
import subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
dataset=sys.argv[1] if len(sys.argv)>1 else r"work\PA2\20260101_20260801"
app=ROOT/"app"/"dashboard"/"warehouse_graph_view.py"
raise SystemExit(subprocess.call([sys.executable,"-m","streamlit","run",str(app),"--","--root",dataset]))
