from pathlib import Path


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
    assert 'backwardsSameEdge' in html
    assert 'sameTimestamp' in html


def test_aisle_wait_pose_is_latched_until_grant():
    root = Path(__file__).resolve().parents[1]
    html = (root / 'studio/static/network_simulation.html').read_text()
    assert "w.status==='WAITING FOR AISLE'" in html
    assert 'ps.hold=true' in html
    assert "if(ps.hold&&!wait){ps.hold=false" in html
    assert 'AISLE_WAIT_BEGIN' in html
    assert 'AISLE_GRANTED' in html
    assert 'waitingNode' in html


def test_pose_state_resets_with_canvas_and_scenario_reset():
    root = Path(__file__).resolve().parents[1]
    html = (root / 'studio/static/network_simulation.html').read_text()
    assert 'workerPoseState.clear();nodeMap.clear()' in html
    assert html.count('workerPoseState.clear()') >= 3
