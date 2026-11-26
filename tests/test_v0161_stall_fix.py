
from pathlib import Path
def test_segment_consuming_movement():
    x=Path("studio/static/lane_showcase.html").read_text()
    assert "while(budget>0 && guard++<40)" in x
    assert "if(len<0.001){o.seg++;o.t=0;continue}" in x
def test_watchdog_clock():
    x=Path("studio/static/lane_showcase.html").read_text()
    assert 'id="simClockMetric"' in x
    assert "Simulation watchdog detected a stalled clock" in x
def test_horizon():
    x=Path("studio/static/lane_showcase.html").read_text()
    assert '<option value="28800" selected>8-hour shift</option>' in x
