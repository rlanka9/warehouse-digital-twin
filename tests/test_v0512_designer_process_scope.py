from pathlib import Path

HTML = Path(__file__).resolve().parents[1] / 'studio' / 'static' / 'travel_path_designer.html'


def test_designer_exposes_wms_driven_process_scope_and_steps():
    text = HTML.read_text(encoding='utf-8')
    assert 'Warehouse Process Scope' in text
    for token in ['procOutbound', 'procInbound', 'procInternal']:
        assert token in text
    for step in [
        'picking', 'packing', 'shipping_staging', 'loading', 'ship',
        'receiving', 'inspection', 'inbound_staging', 'putaway',
        'source_pick', 'travel', 'destination_putaway', 'confirm',
    ]:
        assert f'value="{step}"' in text


def test_process_selection_is_project_state_validated_and_sent_to_runtime():
    text = HTML.read_text(encoding='utf-8')
    assert 'process_config:defaultProcessConfig()' in text
    assert 'function validateWarehouseProcesses' in text
    assert "process_config:JSON.parse(JSON.stringify(w.process_config||defaultProcessConfig()))" in text
    assert 'Selected warehouse process is not valid yet.' in text
