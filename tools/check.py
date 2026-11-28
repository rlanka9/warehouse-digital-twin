"""Isolated developer regression entry point. Run from any directory."""
import argparse, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
FAST=['tests/test_v0512b8961_traffic_policy_engine.py','tests/test_v0512b89621_traffic_policy_panel.py','tests/test_v0512b89622_traffic_point_authoring.py','tests/test_v0512b8960_traffic_wait_owner_visibility.py']
FAST.extend(['tests/test_parking_and_destinations.py','tests/test_parking_execution.py','tests/test_physical_occupancy.py','tests/test_following_runtime.py'])
INTEGRATION=['tests/test_v0512b896221_policy_persistence.py','tests/test_warehouse_project_store.py']
PADC_REFERENCE=Path(r'C:\Development\PrivateFixtures\Warehouse_Spatial_Designer_Project.warehouse.json')

def main():
    p=argparse.ArgumentParser(); p.add_argument('level',choices=['fast','integration','full']); p.add_argument('files',nargs='*'); a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='wdt_check_') as t:
        work=Path(t)/'source'; shutil.copytree(ROOT,work,ignore=shutil.ignore_patterns('.git','.venv','venv','__pycache__','.pytest_cache','.studio_state','.studio_test_state','dist','results','private','*.warehouse.json','*.zip','*.log'))
        env=os.environ.copy(); env.update(WDT_DATA_DIR=str(Path(t)/'.studio_test_state'),WAREHOUSE_TWIN_DATA_DIR=str(Path(t)/'.studio_test_state'),PYTHONPATH=str(work),PYTHONDONTWRITEBYTECODE='1');env.pop('PYTEST_ADDOPTS',None)
        if a.level in ('integration','full') and not env.get('WDT_RECOVERED_PADC_PROJECT') and PADC_REFERENCE.is_file():
            env['WDT_RECOVERED_PADC_PROJECT']=str(PADC_REFERENCE)
        selection=a.files or (FAST if a.level=='fast' else INTEGRATION if a.level=='integration' else ['tests'])
        if a.level!='fast' and (not (shutil.which('chromium') or shutil.which('google-chrome') or shutil.which('chrome'))): raise SystemExit('Chromium or Google Chrome is required')
        start=time.monotonic(); report=Path(t)/'report.xml'
        r=subprocess.run([sys.executable,'-m','pytest','-q',*selection,'--junitxml',str(report)],cwd=work,env=env)
        if r.returncode: return r.returncode
        from xml.etree import ElementTree as ET
        cases=ET.parse(report).findall('.//testcase'); bad=[c for c in cases if any(c.find(k) is not None for k in ('failure','error','skipped'))]
        print(f'{a.level}: {len(cases)} cases, {len(bad)} failed/errors/skipped, {time.monotonic()-start:.1f}s elapsed'); return int(bool(bad) or not cases)
if __name__=='__main__': sys.exit(main())
