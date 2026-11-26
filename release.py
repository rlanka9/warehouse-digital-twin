#!/usr/bin/env python3
"""Warehouse Digital Twin release gate. Python 3.10+."""
import argparse, datetime, hashlib, json, os, re, shutil, subprocess, sys, tempfile, zipfile, traceback
from pathlib import Path
from html.parser import HTMLParser
import xml.etree.ElementTree as ET

EXCLUDED={'.git','.venv','venv','__pycache__','.pytest_cache','.studio_state','.studio_test_state','WarehouseDigitalTwinData','node_modules','private','dist','build','results'}
SCRATCH={'designer_inline.js','designer_tmp.js','network_sim_check.js','network_sim_tmp.js','network_simulation_check.js','sim_inline.js','RELEASE_MANIFEST.json'}
def included(p):
    return not any(x in EXCLUDED for x in p.parts) and p.name not in SCRATCH and not p.name.endswith(('.pyc','.pyo','.zip','.log','.warehouse.json')) and not p.name.startswith('.env')
class Scripts(HTMLParser):
    def __init__(self): super().__init__(); self.active=False; self.parts=[]; self.buf=[]
    def handle_starttag(self,tag,attrs):
        if tag=='script':
            a=dict(attrs); self.active='src' not in a and a.get('type','') in ('','text/javascript','application/javascript','module'); self.buf=[]; self.module=a.get('type')=='module'
    def handle_data(self,data):
        if self.active: self.buf.append(data)
    def handle_endtag(self,tag):
        if tag=='script' and self.active: self.parts.append((''.join(self.buf),self.module)); self.active=False

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--source',type=Path,default=Path.cwd()); ap.add_argument('--version',required=True); ap.add_argument('--out',type=Path,default=Path('dist')); ap.add_argument('--min-tests',type=int,default=396); a=ap.parse_args()
    if not re.fullmatch(r'v\d+(?:\.[0-9]+[A-Za-z]?)+',a.version) or a.min_tests<1: ap.error('Invalid version or test count')
    source=a.source.resolve(); out=a.out.resolve(); out.mkdir(parents=True,exist_ok=True)
    stem='warehouse_digital_twin_'+a.version.replace('.','_'); dest=out/(stem+'.zip'); stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'); logpath=out/(stem+'_'+stamp+'.log')
    with logpath.open('w',encoding='utf-8') as log:
        def say(s): print(s,flush=True); log.write(s+'\n'); log.flush()
        def run(cmd,cwd,env):
            say('$ '+repr(cmd)); p=subprocess.Popen(cmd,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace')
            for line in p.stdout: print(line,end='',flush=True); log.write(line); log.flush()
            if p.wait(): raise RuntimeError(f'Command failed (exit {p.returncode}): {cmd}')
        try:
            if dest.exists(): raise RuntimeError(f'Refusing to overwrite {dest}')
            if not (source/'studio/build_info.py').is_file(): raise RuntimeError('Missing studio/build_info.py: use extracted project root')
            with tempfile.TemporaryDirectory(prefix='wdt_release_') as td:
                work=Path(td); stage=work/'source'; stage.mkdir(); env=os.environ.copy(); env.update(WDT_DATA_DIR=str(work/'.studio_test_state'),WAREHOUSE_TWIN_DATA_DIR=str(work/'.studio_test_state'),PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(stage)); env.pop('PYTEST_ADDOPTS',None)
                for p in sorted(source.rglob('*')):
                    rel=p.relative_to(source)
                    if not included(rel) or p.is_symlink() or not p.is_file() or out in p.parents: continue
                    target=stage/rel; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,target)
                shutil.copy2(Path(__file__).resolve(),stage/'release.py')
                for f in ['studio/app.py','studio/static/travel_path_designer.html','studio/static/network_simulation.html','requirements.txt','tests']:
                    if not (stage/f).exists(): raise RuntimeError('Missing required source: '+f)
                run([sys.executable,'-c',"import sys; from studio.build_info import BUILD_VERSION, BUILD_NUMBER; from studio.app import app; from fastapi.testclient import TestClient; v=sys.argv[1]; c=TestClient(app); assert BUILD_VERSION==v and BUILD_NUMBER==v[1:], (BUILD_VERSION,BUILD_NUMBER,v); r=c.get('/api/build-info'); assert r.status_code==200 and r.json()['build_version']==v and r.json()['build_number']==v[1:]; r=c.get('/api/health'); assert r.status_code==200 and r.json()['build_version']==v; print('Version verified:',v)",a.version],stage,env)
                node=shutil.which('node')
                if not node: raise RuntimeError('Node.js required')
                for f in sorted((stage/'studio/static').glob('*')):
                    if f.suffix=='.js': run([node,'--check',str(f)],stage,env)
                    elif f.suffix=='.html':
                        parser=Scripts(); parser.feed(f.read_text(encoding='utf-8'))
                        for i,(code,module) in enumerate(parser.parts):
                            tmp=work/(f'inline_{i}'+('.mjs' if module else '.cjs')); tmp.write_text(code,encoding='utf-8'); say(f'Checking {f.name} inline script {i}'); run([node,'--check',str(tmp)],stage,env)
                testdir=work/'test'; shutil.copytree(stage,testdir); env['PYTHONPATH']=str(testdir)
                report=work/'pytest.xml'; run([sys.executable,'-m','pytest','tests','-q','--junitxml',str(report)],testdir,env)
                cases=ET.parse(report).findall('.//testcase'); bad=[c for c in cases if any(c.find(k) is not None for k in ('failure','error','skipped'))]
                if bad or len(cases)<a.min_tests: raise RuntimeError(f'Test gate rejected: {len(cases)} cases, {len(bad)} failed/errors/skipped; minimum {a.min_tests}')
                say(f'Test gate passed: {len(cases)} cases, zero skips')
                files={p.relative_to(stage).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(stage.rglob('*')) if p.is_file() and included(p.relative_to(stage))}
                manifest={'version':a.version,'tests_passed':len(cases),'created_utc':stamp,'sha256':files}; (stage/'RELEASE_MANIFEST.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
                fd,tmpname=tempfile.mkstemp(prefix=stem+'_',suffix='.tmp',dir=out); os.close(fd); tmpzip=Path(tmpname)
                try:
                    with zipfile.ZipFile(tmpzip,'w',zipfile.ZIP_DEFLATED) as z:
                        for name in sorted(set(files)|{'RELEASE_MANIFEST.json'}): z.write(stage/name,name)
                    with zipfile.ZipFile(tmpzip) as z:
                        if z.testzip() is not None or set(z.namelist())!=set(files)|{'RELEASE_MANIFEST.json'}: raise RuntimeError('Archive integrity failure')
                        for name,digest in files.items():
                            if hashlib.sha256(z.read(name)).hexdigest()!=digest: raise RuntimeError('Checksum mismatch: '+name)
                    if dest.exists(): raise RuntimeError('Destination appeared during build')
                    os.replace(tmpzip,dest)
                finally: tmpzip.unlink(missing_ok=True)
                say('RELEASE SUCCESS: '+str(dest)); say('SHA256: '+hashlib.sha256(dest.read_bytes()).hexdigest())
            return 0
        except Exception as exc:
            say('RELEASE FAILED: '+str(exc)); say(traceback.format_exc()); return 1
        finally: say('Build log: '+str(logpath))
if __name__=='__main__': sys.exit(main())
