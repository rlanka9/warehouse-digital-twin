from pathlib import Path
def s():return Path("studio/static/lane_showcase.html").read_text()
def test_ui(): assert 'id="demandBtn"' in s() and 'id="demandModal"' in s()
def test_modes(): assert 'value="waveless"' in s() and 'value="wave"' in s()
def test_waveless(): assert 'mean=3600/rate' in s()
def test_wave(): assert 'waveSize' in s() and 'nextWaveAt' in s()
def test_independent(): assert 'processDemand(sd)' in s() and 'Math.max(4,Math.floor(actors.length*.7))' not in s()
def test_backlog(): assert 'injectOrders(demandConfig.initialBacklog,"INITIAL BACKLOG")' in s()
def test_trace(): assert 'releaseSource:source,releaseTime:sim' in s()
