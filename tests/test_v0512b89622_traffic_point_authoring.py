import pathlib
import re
import shutil
import subprocess
import pytest

HTML = pathlib.Path('studio/static/travel_path_designer.html')

@pytest.mark.skipif(not shutil.which('node'), reason='Node.js unavailable')
def test_traffic_point_authoring_and_persistence():
    source = HTML.read_text()
    functions = '\n'.join(re.search(r'^function '+name+r'\(.*$', source, re.M).group(0) for name in ['refreshTrafficPolicySummary','commitTrafficPointChange','placeTrafficPoint','applyTrafficPoint','deleteSelection'])
    script = '''const assert=require('node:assert/strict');
let model={canvas:{width_ft:100,height_ft:100},traffic_policies:{minimum_separation_m:2,junction_stop_seconds:2,approach_speed_mph:1,default_control_type:'stop'},traffic_policy_points:[]};
let selected=null,subselected=null, saved, history=[], count=0;
const fields={};const $=id=>fields[id]??=( {value:'',checked:false,innerHTML:''});
const snapshot=()=>history.push(JSON.stringify(model));const markDirty=()=>saved=JSON.stringify(model);const invalidateNetworkCache=()=>count++;const render=()=>refreshTrafficPolicySummary();const showProps=()=>{};const setTool=()=>{};const uid=()=>String(count);const px=x=>x/2;const alert=msg=>{throw Error(msg)};
const noteTrafficPolicyChange=()=>{};const renderTrafficDiagnostics=()=>{};
''' + functions + '''
placeTrafficPoint([10,20]);assert.equal(JSON.parse(saved).traffic_policy_points.length,1);assert.equal(selected.rule_type,'stop');assert.equal(selected.stop_seconds,undefined);assert.match($('trafficPolicyStatus').innerHTML,/1 control point/);
$('tcpX').value='30';$('tcpY').value='40';$('tcpStop').value='0';$('tcpSpeed').value='0';$('tcpPriority').value='FIFO';$('tcpType').value='yield';$('tcpEnabled').checked=false;$('pName').value='Custom';applyTrafficPoint();let cp=JSON.parse(saved).traffic_policy_points[0];assert.equal(cp.x,15);assert.equal(cp.y,20);assert.equal(cp.stop_seconds,0);assert.equal(cp.approach_speed_mph,0);assert.equal(cp.enabled,false);assert.equal(cp.rule_type,'yield');assert.match($('trafficPolicyStatus').innerHTML,/0 enabled/);
$('tcpStop').value='';$('tcpSpeed').value='';$('tcpPriority').value='';applyTrafficPoint();cp=JSON.parse(saved).traffic_policy_points[0];assert.equal(cp.stop_seconds,undefined);assert.equal(cp.approach_speed_mph,undefined);assert.equal(cp.right_of_way,undefined);
deleteSelection();assert.equal(JSON.parse(saved).traffic_policy_points.length,0);assert.equal(selected,null);assert.equal(JSON.parse(history.at(-1)).traffic_policy_points.length,1);
'''
    subprocess.run(['node','-e',script],check=True)


def test_traffic_point_compiler_preserves_explicit_zero_and_default():
    s=HTML.read_text()
    assert 'stop_seconds:Number(cp.stop_seconds??model.traffic_policies?.junction_stop_seconds??0)' in s
    assert 'approach_speed_mph:Number(cp.approach_speed_mph??model.traffic_policies?.approach_speed_mph??0)' in s
    assert '(model.traffic_policy_points||[]).map(compileTrafficPoint)' in s
    assert 'enabled:cp.enabled!==false' in s


def test_traffic_point_is_selectable_over_paths():
    s=HTML.read_text()
    assert s.index('<g id="trafficPolicy"></g>') > s.index('<g id="handles"></g>')
    assert 'fill:transparent;cursor:pointer;' in s
    assert "e.stopImmediatePropagation();placeTrafficPoint(pt(e));" in s
    assert 'Delete Control Point' in s
