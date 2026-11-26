from pathlib import Path

HTML = Path(__file__).resolve().parents[1] / "studio" / "static" / "travel_path_designer.html"
TEXT = HTML.read_text(encoding="utf-8")

def test_terminate_is_material_not_resource_semantics():
    assert "Terminate material / order flow here" in TEXT
    assert "handling resource still exits through the OUT port" in TEXT

def test_operational_port_builder_always_has_in_and_out():
    start = TEXT.index("function operationalPorts(o)")
    chunk = TEXT[start:start+420]
    assert "role:'in'" in chunk
    assert "role:'out'" in chunk
    assert "if(!o.terminate)" not in chunk

def test_graph_exports_material_termination_separately_from_output_connectivity():
    assert "connected_output:!!states.out,material_flow_terminated:!!o.terminate" in TEXT

def test_output_mode_remains_enabled_when_terminal():
    assert "$('oOutput').disabled=false" in TEXT
