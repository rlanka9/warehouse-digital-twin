
from pathlib import Path
def s():return Path("studio/static/lane_showcase.html").read_text()
def test_experiment_ui(): assert 'id="experimentBtn"' in s() and 'id="experimentModal"' in s()
def test_default_comparisons():
 x=s(); assert "Baseline · 10" in x and "Labor -20% · 8" in x and "Wave · 10" in x
def test_metrics():
 x=s()
 for v in ["Arrived","Completed","Throughput/hr","End Queue","Avg Util.","Aisle Wait"]: assert v in x
def test_same_seed_horizon():
 x=s(); assert "runHeadlessScenario(r,horizon,seed)" in x
def test_wave_and_waveless_supported():
 x=s(); assert 'd.mode==="wave"' in x and 'd.pattern!=="random"' in x
def test_results_persist(): assert "pa2ExperimentResults" in s()
def test_run_config_preserved(): assert 'id="runConfigBtn"' in s() and "applyRunConfiguration" in s()
