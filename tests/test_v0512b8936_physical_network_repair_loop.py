from pathlib import Path

HTML = Path('studio/static/travel_path_designer.html').read_text(encoding='utf-8')


def test_bridge_safety_accepts_physical_components_and_wms_issues():
    assert "['wms_workload','component'].includes(x.kind)" in HTML


def test_bulk_safe_repairs_switch_scope_before_and_after_wms_diagnostic():
    assert "eligibleKinds=wmsDiagnosticReport?['wms_workload']:['component']" in HTML


def test_repair_panel_enables_physical_component_workflow_before_wms():
    assert "componentIssues=d.issues.filter(q=>q.kind==='component')" in HTML
    assert "if(!x||x.kind!=='component')" in HTML


def test_accept_button_supports_both_repair_issue_types():
    assert "['component','wms_workload'].includes(x.kind)" in HTML


def test_physical_repairs_are_persisted_as_network_repair_bridges():
    assert "x.kind==='component'?'Network Repair Bridge':'WMS Repair Bridge'" in HTML
    assert "'PHYSICAL_NETWORK_DIAGNOSTIC':'WMS_NETWORK_DIAGNOSTIC'" in HTML
