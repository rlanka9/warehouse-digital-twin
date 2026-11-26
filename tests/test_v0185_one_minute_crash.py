
from pathlib import Path
def s(): return Path("studio/static/lane_showcase.html").read_text()
def test_bin_point_uses_existing_geometry_function():
    x=s()
    assert "let depth=pickDepth(a,o.bin)[1];" in x
    assert "binDepthY(" not in x
    assert "function pickDepth(a,bin)" in x
def test_no_compensating_watchdog():
    x=s()
    assert "recoverStalledResource" not in x
    assert "progressKey(o)" not in x
def test_pick_dwell_still_present():
    x=s()
    assert 'beginActivity(o,"PICKING AT BIN",dwell' in x
    assert 'o.state="Traveling";o.routePhase="FROM_BIN"' in x
def test_pack_dwell_still_present():
    x=s()
    assert 'beginActivity(o,"DROPPING AT PACK"' in x
def test_live_task_countdown_still_present():
    x=s()
    assert 'Picking · "+(o.bin||"Bin")+" · "+Math.ceil(o.activityRemaining)+" sim sec"' in x
