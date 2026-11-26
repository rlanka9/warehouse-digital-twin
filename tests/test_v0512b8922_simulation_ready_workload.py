
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def test_reconciliation_page_exports_simulation_ready_workload():
    s=(ROOT/'studio/static/data_reconcile.html').read_text()
    assert 'Export Simulation-Ready Workload' in s
    assert "warehouse-real-workload-v1" in s
    assert "source_access_node_id" in s
    assert "simulation_ready_wms_workload.json" in s


def test_simulation_accepts_reconciled_workload():
    s=(ROOT/'studio/static/network_simulation.html').read_text()
    assert 'Import Reconciled WMS Workload' in s
    assert 'realWorkloadFile' in s
    assert '/api/designer/runtime/import-workload' in s
    assert 'Use Generated Demand' in s


def test_runtime_has_workload_import_endpoint_and_graph_validation():
    s=(ROOT/'studio/app.py').read_text()
    assert '@app.post("/api/designer/runtime/import-workload")' in s
    assert 'warehouse-real-workload-v1' in s
    assert 'compile_runtime_package(candidate)' in s
    assert 'unreachable_tasks' in s


def test_designer_runtime_resolves_exported_wms_bin_to_executable_access_node():
    s=(ROOT/'warehouse_des/designer.py').read_text()
    assert 'access_by_wms_bin' in s
    assert "row.get('source_bin')" in s
    assert "'task_id'" in s


def test_runtime_import_path_has_deepcopy_available():
    s=(ROOT/'studio/app.py').read_text()
    assert 'from copy import deepcopy' in s
    assert 'candidate=deepcopy(APPLIED_DESIGNER_RUNTIME)' in s


def test_historical_release_mode_preserves_imported_release_time():
    from types import SimpleNamespace
    from warehouse_des.runtime.release import release_time, wave_id_for
    order=SimpleNamespace(release_time=137.5)
    cfg={"mode":"historical"}
    assert release_time(order,cfg)==137.5
    assert wave_id_for(137.5,cfg) is None
