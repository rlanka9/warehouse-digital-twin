
from pathlib import Path
def s():return Path("studio/static/lane_showcase.html").read_text()
def test_run_config_ui(): assert 'id="runConfigBtn"' in s() and 'id="runConfigModal"' in s()
def test_combines_inputs():
 x=s()
 for v in ["Demand Profile","Supply Profile","Random Seed","Horizon","Playback Speed"]: assert v in x
def test_named_runs(): assert 'id="rcName"' in s() and "pa2RunProfiles" in s()
def test_seeded_rng():
 x=s(); assert "function setSeed(v)" in x and "function simRandom()" in x and "setSeed(runConfig.seed)" in x
def test_supply_presets(): 
 x=s(); assert '"All 10 Resources"' in x and '"8 Resources"' in x and '"6 Resources"' in x
def test_demand_presets():
 x=s(); assert '"Baseline Waveless"' in x and '"Wave 40 / 30m"' in x and '"Peak Waveless"' in x
def test_apply_resets_run(): assert "function applyRunConfiguration()" in s() and "reset();addEvent" in s()
def test_existing_engines_preserved():
 x=s(); assert "processDemand(sd)" in x and 'id="resourcesBtn"' in x
