
from pathlib import Path
def s(): return Path("studio/static/lane_showcase.html").read_text()
def test_labels_are_simulation_seconds():
    x=s()
    assert 'Math.ceil(o.activityRemaining)+" sim sec"' in x
    assert 'o.activityRemaining.toFixed(1)+" sim sec"' in x
def test_playback_speed_scales_sim_delta():
    x=s()
    assert 'm=Number(speed.value),sd=dt*m' in x
    assert 'sim+=sd' in x
def test_same_sim_delta_drives_activities():
    x=s()
    assert 'actors.forEach(a=>move(a,sd))' in x
    assert 'let used=Math.min(budget,o.activityRemaining)' in x
    assert 'o.activityRemaining-=used' in x
