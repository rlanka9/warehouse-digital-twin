from pathlib import Path
def test_run_preserved():
 x=Path("studio/static/lane_showcase.html").read_text(); assert 'run.onclick=()=>{' in x and 'requestAnimationFrame(loop)' in x
def test_bundle_semantics():
 x=Path("studio/static/lane_showcase.html").read_text(); assert 'kind:"PICKER"' in x and 'kind:"PICKING_RESOURCE"' not in x
def test_labels_and_resources():
 x=Path("studio/static/lane_showcase.html").read_text(); assert 'class:"resourceActor"' in x and 'resourceConfig.filter(r=>r.enabled)' in x and 'document.querySelector("#resourceApply").onclick' in x
