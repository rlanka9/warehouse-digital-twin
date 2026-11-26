import pathlib
import re
import shutil
import subprocess
import pytest


def test_traffic_panel_uses_compiled_session_scenario():
    text = pathlib.Path('studio/static/network_simulation.html').read_text()
    assert 'renderTrafficPolicy(d.scenario)' in text
    assert 'NOT INITIALIZED — WMS network blocked' in text
    assert 'policy not verified' in text


@pytest.mark.skipif(not shutil.which('node'), reason='Node.js unavailable')
def test_traffic_panel_rendering():
    text = pathlib.Path('studio/static/network_simulation.html').read_text()
    fn = text[text.index('function renderTrafficPolicy('):text.index('async function prepare(){')]
    safe = re.search(r'^function safe\(v\).*$', text, re.M).group(0)
    script = '''const assert=require('node:assert/strict'); const panel={}; const $=()=>panel;\n''' + safe + '\n' + fn + '''
renderTrafficPolicy({traffic:{policies:{minimum_separation_m:4,junction_stop_seconds:2,approach_speed_mph:2,right_of_way:'MAIN_PATH_FIRST'},control_points:[{enabled:true},{enabled:false}]}});
for(const s of ['4 m','2 sec','2 mph','MAIN_PATH_FIRST','1 enabled / 2 compiled','metadata only','LOADED FROM DES']) assert.ok(panel.innerHTML.includes(s),s);
renderTrafficPolicy({traffic:{policies:{},control_points:[]}});assert.ok(panel.innerHTML.includes('NOT CONFIGURED'));
renderTrafficPolicy(null,'BLOCKED');assert.equal(panel.textContent,'BLOCKED');
renderTrafficPolicy({traffic:{policies:{right_of_way:'<img>'}}});assert.ok(panel.innerHTML.includes('&lt;img&gt;'));
'''
    subprocess.run(['node','-e',script],check=True)
