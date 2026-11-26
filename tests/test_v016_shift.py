
from pathlib import Path
import json

def test_default_8_hour_shift_and_horizon_control():
    x=Path("studio/static/lane_showcase.html").read_text()
    assert '<option value="28800" selected>8-hour shift</option>' in x
    assert "Simulation Complete" in x
    assert "Shift Progress" in x

def test_continuous_demand_for_horizon():
    x=Path("studio/static/lane_showcase.html").read_text()
    assert "processDemand(sd)" in x and "while(demandAcc>=mean" in x
    assert "if(sim>=limit)" in x
    assert 'completed=true' in x

def test_shift_config():
    c=json.loads(Path("config/scenarios/pa2_shift_simulation.json").read_text())
    assert c["default_horizon_seconds"]==28800
    assert c["continuous_demand"] is True
    assert c["completion_rule"]=="stop_at_horizon"
