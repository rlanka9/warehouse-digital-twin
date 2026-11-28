from pathlib import Path
import subprocess


def test_live_simulation_has_one_worker_transform_writer_and_pose_state():
    root = Path(__file__).resolve().parents[1]
    html = (root / 'studio/static/network_simulation.html').read_text()
    # The worker transform must be written only by applyWorkerVisual.
    assert 'function applyWorkerVisual' in html
    assert 'workerPoseState=new Map()' in html
    assert 'function stableWorkerPose' in html
    worker_block = html.split('function applyWorkerVisual',1)[1].split('function renderWorkersAt',1)[0]
    assert worker_block.count("v.g.setAttribute('transform'") == 1
    assert 'SINGLE WRITER for forklift SVG position' in html
    assert 't<previous.time-1e-9' in html
    assert 'acceptPlaybackUpdate' in html


def test_aisle_wait_pose_is_latched_until_grant():
    root = Path(__file__).resolve().parents[1]
    html = (root / 'studio/static/network_simulation.html').read_text()
    assert 'const held=waitingNode?nodeMap.get(waitingNode):null' in html
    assert "status='TRAVELING';waitingNode=''" in html
    assert 'AISLE_WAIT_BEGIN' in html
    assert 'AISLE_GRANTED' in html
    assert 'waitingNode' in html


def test_pose_state_resets_with_canvas_and_scenario_reset():
    root = Path(__file__).resolve().parents[1]
    html = (root / 'studio/static/network_simulation.html').read_text()
    reset = html.split('function resetResourcePlayback(data){',1)[1].split('function setCanvasView',1)[0]
    assert 'workerPoseState.clear()' in reset
    assert 'receiveWorkers(data.snapshot,0,true)' in reset
    assert 'if(viewLayout===L' in html


def test_worker_projection_uses_edges_and_holds_during_stop_wait_and_invalid_update():
    html = (Path(__file__).resolve().parents[1] / "studio/static/network_simulation.html").read_text(encoding="utf-8")
    helpers = html[html.index("function validPoint"):html.index("function newResourceStats")]
    reducer = html[html.index("function initialWorkerState"):html.index("function shortWorkerId")]
    script = """
const assert=require('node:assert/strict');
const nodeMap=new Map([['A',{x:0,y:0}],['J',{x:10,y:0}],['B',{x:10,y:10}]]);
const workerStates=new Map(),workerPoseState=new Map();
const resourceRoster=new Map([['F',{anchor:nodeMap.get('A'),time:0}]]);
const workerStreams=new Map([['F',[
 {event:'EDGE_ENTER',time_min:1,end_min:2,from_node:'A',to_node:'J',edge_id:'E1'},
 {event:'TRAFFIC_CONTROL_STOP_BEGIN',time_min:2,node_id:'J'},
 {event:'TRAFFIC_CONTROL_STOP_COMPLETE',time_min:2.1,node_id:'J'},
 {event:'HEADWAY_CLEARANCE_BEGIN',time_min:2.1},
 {event:'HEADWAY_CLEARANCE_COMPLETE',time_min:2.2},
 {event:'EDGE_EXIT',time_min:2.2,to_node:'J'},
 {event:'AISLE_WAIT_BEGIN',time_min:2.2,entry_node:'J'},
 {event:'AISLE_GRANTED',time_min:3},
 {event:'EDGE_ENTER',time_min:3,end_min:4,from_node:'J',to_node:'B',edge_id:'E2'},
 {event:'EDGE_EXIT',time_min:4,to_node:'B'},
 {event:'EDGE_ENTER',time_min:5,end_min:6,from_node:'B',to_node:'unknown',edge_id:'E3'},
]]]);
const resourceStats={invalid:0,discontinuities:0};
const resourceEvent=()=>{};
let playing=false,playbackError=null,bufferedUntil=9;
""" + helpers + reducer + """
function point(t){const p=stableWorkerPose(stateAt('F',t),t);return [p.x,p.y]}
assert.deepEqual(point(0),[0,0]);
assert.deepEqual(point(1.5),[5,0]);
for(const t of [2,2.05,2.15,2.5])assert.deepEqual(point(t),[10,0]);
assert.deepEqual(point(3.5),[10,5]);
assert.deepEqual(point(5.5),[10,10]);
assert.equal(stateAt('F',5.5).stale,true);
assert.equal(resourceStats.invalid,1);
assert.deepEqual(point(1.5),[10,10]);
"""
    subprocess.run(["node", "-e", script], check=True)
