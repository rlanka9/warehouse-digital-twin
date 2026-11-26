
from pathlib import Path
def test_v013_dashboard():
    x=Path("studio/static/lane_showcase.html").read_text()
    for s in ["PA2 Warehouse Simulation","Lane-Based Digital Twin","Key Metrics","Event Stream",
              "Selected Entity","Aisle Queue Status","Lane Utilization","Throughput Trend",
              "Receiving Zone","Pack Zone","Ship Zone"]:
        assert s in x
def test_animation():
    x=Path("studio/static/lane_showcase.html").read_text()
    assert "requestAnimationFrame" in x and "Forklift Traffic" in x and "Waiting for aisle" in x
