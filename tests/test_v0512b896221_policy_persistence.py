"""Exercise the real Designer HTML in Chromium, then the real DES HTTP endpoints.
Browser storage and download transport are substituted for sandbox restrictions.
"""
import json
import shutil
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
import studio.app as appmod


def test_save_button_is_in_executable_inline_script():
    from html.parser import HTMLParser
    class Scripts(HTMLParser):
        def __init__(self): super().__init__(); self.active=False; self.inline=[]
        def handle_starttag(self, tag, attrs):
            if tag=='script': self.active='src' not in dict(attrs)
        def handle_endtag(self, tag):
            if tag=='script': self.active=False
        def handle_data(self, data):
            if self.active: self.inline.append(data)
    p=Scripts();p.feed(Path('studio/static/travel_path_designer.html').read_text())
    assert "$('saveTrafficPolicyBtn').onclick=saveTrafficPolicy" in ''.join(p.inline)


def test_policy_browser_save_export_reload_compile_and_des(tmp_path,monkeypatch):
    pw=pytest.importorskip('playwright.sync_api')
    chromium=shutil.which('chromium') or shutil.which('google-chrome') or shutil.which('chrome')
    if not chromium: pytest.skip('Chromium unavailable')
    old_sessions=dict(appmod.LIVE_SESSIONS)
    for key in ['APPLIED_DESIGNER_RUNTIME','LATEST_WMS_NETWORK_DIAGNOSTIC','LATEST_WMS_WORKLOAD_SOURCE','ACTIVE_LIVE_SESSION_ID']:
        monkeypatch.setattr(appmod,key,None)
    monkeypatch.setattr(appmod,'DATA_SAP_STATE',{'selected_mode':'generated'})
    html=Path('studio/static/travel_path_designer.html').read_text()
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=chromium,args=['--no-sandbox'])
        try:
            page=browser.new_page();page.on('dialog',lambda d:d.accept())
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.evaluate('''()=>{window.store={};Object.defineProperty(window,'localStorage',{value:{getItem:k=>store[k]??null,setItem:(k,v)=>store[k]=v,removeItem:k=>delete store[k]}});window.fetch=async(url,opt)=>{if(url==='/api/designer/runtime/apply'){window.applied=JSON.parse(opt.body).package;return {ok:true,json:async()=>({})}}return {ok:true,json:async()=>({})}};window.downloads=[];URL.createObjectURL=b=>{downloads.push(b.text());return 'blob:fake'};URL.revokeObjectURL=()=>{};HTMLAnchorElement.prototype.click=function(){}}''')
            page.set_content(html,wait_until='domcontentloaded')
            page.wait_for_function("typeof $('saveTrafficPolicyBtn').onclick==='function'")
            # Small connected warehouse fixture, using real graph compiler and export/import handlers.
            page.evaluate('''()=>{let w=activeWarehouse();w.name='Traffic E2E';w.demand.orders_per_hour=1;w.demand.avg_lines_per_order=1;w.demand.shift_hours=1;w.supply.forklifts=1;w.supply.pickers=0;w.process_config.internal.enabled=true;model.paths.push({id:'P1',type:'path',name:'Main',points:[[0,50],[50,50],[100,50]],modes:['forklift'],direction:'both',width_ft:4,capacity:1,speed_ft_s:5,cost_multiplier:1,enabled:true});model.racks.push({id:'R1',type:'rack',name:'Rack1',x:45,y:60,w:10,h:10,bays:1,levels:1,orientation:'horizontal',service_enabled:true,access_points:[{id:'A1',bay:1,side:'A',point:[50,50],rack_point:[50,60],path_id:'P1',modes:['forklift'],enabled:true}]});model.traffic_policy_points.push({id:'TC1',type:'traffic_policy_point',name:'Stop',x:50,y:50,rule_type:'stop',enabled:true});materializeAllBins();invalidateNetworkCache();render();syncProcessUI()}''')
            for field in ['tpSeparation','tpStopSeconds','tpApproachMph']: page.locator('#'+field).fill('2')
            page.locator('#saveTrafficPolicyBtn').click()
            summary=page.locator('#trafficPolicyStatus').inner_text()
            for value in ['2 m','2 s','2 mph','1 control point']: assert value in summary
            saved=page.evaluate("JSON.parse(store.warehouseSimulationStudioProject).warehouses[0].layout.traffic_policies")
            assert [saved[k] for k in ['minimum_separation_m','junction_stop_seconds','approach_speed_mph']]==[2,2,2]
            page.locator('#saveBtn').click()
            exported=json.loads(page.evaluate('async()=>await downloads.at(-1)'))
            assert exported['warehouses'][0]['layout']['traffic_policies']==saved
            assert exported['warehouses'][0]['layout']['travel_graph']['traffic_policies']==saved
            file=tmp_path/'test.warehouse.json';file.write_text(json.dumps(exported))
            page.evaluate("model.traffic_policies={};syncTrafficPolicyUI()")
            page.locator('#jsonFile').set_input_files(str(file))
            page.wait_for_function("$('tpSeparation').value==='2' && $('tpStopSeconds').value==='2' && $('tpApproachMph').value==='2'")
            page.locator('#applySimulationBtn').evaluate('(el)=>el.click()')
            page.wait_for_function('!!window.applied',timeout=5000)
            package=page.evaluate('window.applied')
            assert not errors,errors
        finally: browser.close()
    c=TestClient(appmod.app)
    try:
        r=c.post('/api/designer/runtime/apply',json={'package':package});assert r.status_code==200,r.text
        pkg=c.get('/api/designer/runtime/applied').json()
        r=c.post('/api/designer/live/start',json={'package':pkg});assert r.status_code==200,r.text
        result=r.json();traffic=result['scenario']['traffic'];assert traffic['policies']==saved
        assert len(traffic['control_points'])==1
        assert traffic['control_points'][0]['stop_seconds']==2
        assert traffic['control_points'][0]['approach_speed_mph']==2
        r=c.post('/api/live/advance',json={'session_id':result['session_id'],'delta_minutes':60,'max_events':100000});assert r.status_code==200,r.text
        events=appmod.LIVE_SESSIONS[result['session_id']]['runtime'].log
        assert any(e['event']=='TRAFFIC_CONTROL_STOP_BEGIN' for e in events)
        assert any(e['event']=='HEADWAY_CLEARANCE_BEGIN' for e in events)
    finally:
        appmod.LIVE_SESSIONS.clear();appmod.LIVE_SESSIONS.update(old_sessions)
