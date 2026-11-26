
from pathlib import Path
def s(): return Path("studio/static/lane_showcase.html").read_text()
def test_bin_level(): assert "function binLevel(bin)" in s()
def test_height_penalty(): assert "(level-1)*r.levelSeconds" in s()
def test_pick_state(): assert '"PICKING AT BIN"' in s()
def test_drop_state(): assert '"DROPPING AT PACK"' in s()
def test_time_budget(): assert "o.activityRemaining-=used;budget-=used" in s()
def test_deepest_bin_detection(): assert "function isBinPoint(o,p)" in s() and "isBinPoint(o,cur)" in s()
def test_configurable():
 x=s()
 for f in ["alignBase","levelSeconds","dropBase"]: assert 'data-f="'+f+'"' in x
def test_old_profile_migration(): assert "if(r.alignBase==null)r.alignBase=4" in s()
