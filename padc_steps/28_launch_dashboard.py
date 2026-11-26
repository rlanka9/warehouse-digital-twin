from __future__ import annotations
import argparse, subprocess, sys
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--app",default="app/dashboard/pa2_dashboard.py")
    p.add_argument("--port",type=int,default=8501)
    a=p.parse_args()
    cmd=[sys.executable,"-m","streamlit","run",str(Path(a.app)),"--server.port",str(a.port),"--server.headless","true"]
    raise SystemExit(subprocess.call(cmd))

if __name__=="__main__": main()
