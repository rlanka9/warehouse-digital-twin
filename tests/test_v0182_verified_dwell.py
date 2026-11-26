
from pathlib import Path
def s(): return Path("studio/static/lane_showcase.html").read_text()
def test_explicit_route_phase():
 x=s()
 for v in ['routePhase="TO_BIN"','routePhase="FROM_BIN"','routePhase="AT_PACK"','routePhase="RETURN_HOME"']: assert v in x
def test_bin_point_trigger():
 x=s(); assert "function isBinPoint(o,p)" in x and 'isBinPoint(o,cur)' in x
def test_pick_dwell_stops_actor():
 x=s(); assert 'beginActivity(o,"PICKING AT BIN",dwell' in x and 'if(o.activityRemaining>0)' in x
def test_countdown_visible():
 x=s(); assert 'Math.ceil(o.activityRemaining)+" sim sec"' in x and "Activity Remaining" in x
def test_pack_after_pick():
 x=s(); assert 'o.routePhase==="FROM_BIN"&&!o.dropProcessed' in x
