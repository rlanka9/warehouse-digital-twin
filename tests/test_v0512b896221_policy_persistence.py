"""Exercise Designer persistence and DES handoff in Chromium."""
import base64
from contextlib import closing
from copy import deepcopy
import json
from math import cos, radians, sin
import os
import shutil
import socket
import sqlite3
import threading
import time
from types import SimpleNamespace
from pathlib import Path
import pytest
import uvicorn
import studio.app as appmod
from warehouse_des.runtime.model import WarehouseOrder


@pytest.fixture
def studio_origin(monkeypatch, tmp_path):
    monkeypatch.setattr(appmod, 'PERSISTENT_DATA_ROOT', tmp_path / 'server-data')
    monkeypatch.setattr(appmod, 'SPATIAL_CONTEXT_STATE_FILE', tmp_path / 'spatial.json')
    monkeypatch.setattr(appmod, 'CURRENT_DESIGNER_SPATIAL_CONTEXT', None)
    for key in ("APPLIED_DESIGNER_RUNTIME", "LATEST_WMS_NETWORK_DIAGNOSTIC",
                "LATEST_WMS_WORKLOAD_SOURCE", "ACTIVE_LIVE_SESSION_ID"):
        monkeypatch.setattr(appmod, key, None)
    monkeypatch.setattr(appmod, "DATA_SAP_STATE", {"selected_mode": "generated"})
    monkeypatch.setattr(appmod, "LIVE_SESSIONS", {})
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(appmod.app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.02)
            assert server.started
            yield origin
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive()


if os.environ.get("WDT_VISUALIZATION_PROJECT_DB"):
    def test_saved_project_stop_marker_on_simulation_canvas(studio_origin):
        source = Path(os.environ["WDT_VISUALIZATION_PROJECT_DB"]).resolve(strict=True)
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
            revision, payload = db.execute(
                "SELECT revision, payload FROM projects WHERE id = ?",
                (os.environ["WDT_VISUALIZATION_PROJECT_ID"],),
            ).fetchone()
        project = json.loads(payload)
        warehouse = next(w for w in project["warehouses"] if w["id"] == project["active_warehouse_id"])
        point_id = os.environ["WDT_VISUALIZATION_POINT_ID"]
        package = {**warehouse, "schema": "warehouse-simulation-runtime-v3",
                   "warehouse_id": warehouse["id"], "warehouse_name": warehouse["name"],
                   "project_id": project["id"], "project_revision": revision - 1}
        pw = pytest.importorskip("playwright.sync_api")
        chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
        with pw.sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            for expected_revision in range(revision):
                persisted = page.request.put(studio_origin + "/api/designer/project", data={
                    "project": project, "expected_revision": expected_revision,
                })
                assert persisted.ok
            applied = page.request.post(studio_origin + "/api/designer/runtime/apply", data={"package": package})
            assert applied.ok
            with page.expect_response("**/api/designer/live/start", timeout=60000) as result:
                page.goto(studio_origin + "/simulation")
            assert result.value.ok
            snapshot = appmod.LIVE_SESSIONS[appmod.ACTIVE_LIVE_SESSION_ID]["last_snapshot"]
            point = next(point for point in snapshot["traffic_control_points"] if point["id"] == point_id)
            assert point["node_id"] == "N0613"
            page.wait_for_function("!preparing && !pumping")
            marker = page.locator(f'[data-traffic-control-id="{point_id}"]')
            pw.expect(page.locator("#mClock")).to_have_text("00:00:00")
            pw.expect(page.locator("#showTrafficControls")).to_be_checked()
            pw.expect(marker).to_have_attribute("transform", "translate(515 265)")
            marker.click()
            inspector = page.locator("#trafficControlInspector")
            for text in (point_id, "4 s", "2 mph"):
                pw.expect(inspector).to_contain_text(text)
            pw.expect(page.locator("#trafficControlFreshness")).to_contain_text(
                f"match saved project revision {revision} (applied revision {revision - 1})")
            page.locator("#showTrafficControls").uncheck()
            pw.expect(marker).to_have_count(0)
            page.locator("#showTrafficControls").check()
            pw.expect(marker).to_have_count(1)
            initial_view = page.locator("#svg").get_attribute("viewBox")
            page.locator("#zoomIn").click()
            zoomed_view = page.locator("#svg").get_attribute("viewBox")
            assert zoomed_view != initial_view
            box = page.locator("#svg").bounding_box()
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down(button="middle")
            page.mouse.move(x + 30, y + 20)
            page.mouse.up(button="middle")
            panned_view = page.locator("#svg").get_attribute("viewBox")
            assert panned_view != zoomed_view
            page.locator("#run").click()
            page.locator("#pause").click()
            with page.expect_response("**/api/designer/live/start"):
                page.locator("#reset").click()
            page.wait_for_function("!preparing && !pumping")
            pw.expect(page.locator("#svg")).to_have_attribute("viewBox", panned_view)
            pw.expect(marker).to_have_attribute("transform", "translate(515 265)")
            with page.expect_download() as download:
                page.locator("#exportSimulationTrafficDiagnostics").click()
            diagnostics = json.loads(download.value.path().read_text(encoding="utf-8"))
            assert {diagnostics["counts"][key] for key in ("runtime_initialized", "browser_received", "rendered", "visible")} == {1}
            assert diagnostics["points"][0]["svg"] == {"x": 515, "y": 265}
            assert not diagnostics["rendering_errors"] and not errors

            # Traverse a real incoming edge deterministically without changing the saved workload.
            session = appmod.LIVE_SESSIONS[appmod.ACTIVE_LIVE_SESSION_ID]
            runtime = appmod.ConcurrentWarehouseRuntime(session["scenario"])
            edge = next(edge for edge in runtime.network.edges.values()
                        if edge.b == point["node_id"] and edge.distance_ft > 0 and "forklift" in edge.allowed_modes)
            worker = SimpleNamespace(id="verification-forklift", current_job_id="verification-job")
            runtime.env.process(runtime.traffic.edge(worker, edge.id, "forklift", 10, edge.a, edge.b))
            runtime.env.run()
            begin, end = [event for event in runtime.log if event["event"] in
                          {"TRAFFIC_CONTROL_STOP_BEGIN", "TRAFFIC_CONTROL_STOP_COMPLETE"}]
            assert begin["control_point_id"] == end["control_point_id"] == point_id
            assert abs((end["time_min"] - begin["time_min"]) * 60 - 4) < 0.001
            browser.close()


def test_policy_commit_refresh_switch_and_errors_on_studio_origin(studio_origin, tmp_path, monkeypatch):
    pw = pytest.importorskip("playwright.sync_api")
    chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
    assert chrome
    with pw.sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        page = browser.new_page()
        dialogs = []

        def accept(dialog):
            dialogs.append(dialog.message)
            dialog.accept()

        page.on("dialog", accept)
        page.goto(studio_origin + "/designer")
        portfolio = page.evaluate("""() => {
            const one = activeWarehouse(), two = blankWarehouse('Second');
            Object.assign(one.layout.canvas,{width_px:1200,height_px:700,width_ft:1200,height_ft:700});
            one.process_config.internal.enabled = true;
            one.layout.paths.push({id:'main', name:'Main', points:[[0,50],[50,50],[100,50]], modes:['forklift'],
                direction:'both', width_ft:4, capacity:1, speed_ft_s:5, cost_multiplier:1, enabled:true});
            one.layout.racks.push({id:'R1', name:'Rack1', x:45, y:60, w:10, h:10, bays:1, levels:1,
                orientation:'horizontal', service_enabled:true, bins:[{bay:1,level:1,bin_name:'P056502',
                source_system:'SAP',warehouse_number:'PA2',storage_type:'500',physical_aisle_id:'PA::P::A05',
                location_id:'PA2:500:P056502',access_node_id:'ACCESS::PA2:500:P056502'}], access_points:[{id:'A1', bay:1, side:'A',
                point:[50,50], rack_point:[50,60], path_id:'main', modes:['forklift'], enabled:true}]});
            two.layout.paths.push({id:'other', points:[[0,70],[100,70]], modes:['forklift'], enabled:true});
            two.layout.traffic_policies.minimum_separation_m = 9;
            return {...project, warehouses:[one, two]};
        }""")
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"><!--' + b"x" * (5 * 1024 * 1024) + b'--></svg>'
        background = {"data_url": "data:image/svg+xml;base64," + base64.b64encode(svg).decode("ascii")}
        portfolio["id"] = "oversized-portfolio"
        portfolio["warehouses"][0]["layout"]["background"] = background
        source = tmp_path / "source.warehouse.json"
        source.write_text(json.dumps(portfolio), encoding="utf-8")
        page.locator("#jsonFile").set_input_files(source)
        page.wait_for_function("!changingProject && project.warehouses.length === 2")
        assert page.evaluate("""() => {
            try { localStorage.setItem('quota-probe', JSON.stringify(project)); }
            catch (error) { return error.name; }
            finally { localStorage.removeItem('quota-probe'); }
        }""") == "QuotaExceededError"
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        for field, value in zip(("tpSeparation", "tpStopSeconds", "tpApproachMph"), ("2", "4", "2")):
            page.locator("#" + field).fill(value)
        page.locator("#saveTrafficPolicyBtn").click()
        assert "4 s" in page.locator("#trafficPolicyStatus").inner_text()
        pw.expect(page.locator("#trafficPolicyFeedback")).to_have_text("Traffic policy saved to server.")
        page.locator('[data-tool="trafficpoint"]').click()
        canvas_position = page.locator("#canvas").evaluate("""canvas => {
            const point = new DOMPoint(51, 50).matrixTransform(canvas.getScreenCTM());
            return [point.x, point.y];
        }""")
        page.mouse.click(*canvas_position)
        pw.expect(page.locator("#tcpType")).to_have_value("stop")
        page.locator("#pName").fill("Receiving STOP")
        page.locator("#applyBtn").click()
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        authored = page.evaluate("activeWarehouse().layout.traffic_policy_points[0]")
        persisted = page.request.get(studio_origin + "/api/designer/project", params={
            "project_id": portfolio["id"], "policy_only": "true",
        }).json()
        assert persisted["size_bytes"] > 6 * 1024 * 1024
        assert persisted["policies"][0]["policy"]["junction_stop_seconds"] == 4
        assert page.evaluate("localStorage.getItem('warehouseSimulationStudioProject')") is None
        assert page.evaluate("activeWarehouse().layout.traffic_policies.junction_stop_seconds") == 4
        page.locator("#warehouseSelect").select_option(label="Second")
        assert page.evaluate("graph().traffic_policies.minimum_separation_m") == 9
        page.locator("#tpSeparation").fill("6")
        page.locator("#saveTrafficPolicyBtn").click()
        pw.expect(page.locator("#trafficPolicyFeedback")).to_have_text("Traffic policy saved to server.")
        page.locator("#warehouseSelect").select_option(value=portfolio["active_warehouse_id"])
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        page.evaluate("localStorage.removeItem('wdtActiveWarehouseProject')")
        page.reload()
        pw.expect(page.locator("#tpStopSeconds")).to_have_value("4")
        assert page.evaluate("activeWarehouse().layout.traffic_policy_points[0]") == authored
        page.wait_for_function("""async () => {
            const response = await fetch('/api/designer/current-spatial-context');
            return (await response.json()).spatial_bins === 1;
        }""")
        reconciled = page.request.post(studio_origin + "/api/data/sap/reconcile-current", data={
            "rows": [{"warehouse": "PA2", "source_storage_type": "500", "source_bin": "P056502",
                      "destination_storage_type": "916", "destination_bin": "D1", "movement_type": "601"}],
        })
        assert reconciled.ok, reconciled.text()
        assert reconciled.json()["source_resolved"] == 1
        with page.expect_download() as download:
            page.locator("#saveBtn").click()
        exported = tmp_path / "export.warehouse.json"
        download.value.save_as(exported)
        exported_project = json.loads(exported.read_text(encoding="utf-8"))
        layout = exported_project["warehouses"][0]["layout"]
        assert layout["traffic_policies"] == layout["travel_graph"]["traffic_policies"]
        assert layout["traffic_policy_points"] == [authored]
        assert layout["travel_graph"]["traffic_policy_points"][0]["warehouse_id"] == portfolio["active_warehouse_id"]
        assert layout["background"] == background
        assert layout["racks"][0]["bins"][0]["bin_name"] == "P056502"
        assert exported_project["warehouses"][1]["layout"]["traffic_policies"]["minimum_separation_m"] == 6
        page.locator("#jsonFile").set_input_files(exported)
        page.wait_for_function("!changingProject")
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        page.locator("#applySimulationBtn").click()
        pw.expect(page.locator("#applySimulationBtn")).to_have_text("Applied ✓")
        assert "applied successfully" in dialogs[-1], dialogs[-1]
        applied = page.request.get(studio_origin + "/api/designer/runtime/traffic-policy").json()
        assert applied["policies"]["junction_stop_seconds"] == 4
        assert applied["control_point_count"] == 1
        control = applied["control_points"][0]
        assert control["id"] == authored["id"]
        assert control["compiled_x_ft"] == 50
        assert control["compiled_y_ft"] == 50
        assert control["stop_seconds_override"] is None
        assert control["stop_seconds"] == 4
        assert control["approach_speed_mph"] == 2
        package = page.request.get(studio_origin + "/api/designer/runtime/applied").json()
        started = page.request.post(studio_origin + "/api/designer/live/start", data={"package": package})
        assert started.ok, started.text()
        session = started.json()
        assert session["snapshot"]["traffic_control_points"][0]["id"] == control["id"]
        assert session["scenario"]["traffic"]["policies"]["junction_stop_seconds"] == 4
        assert appmod.LIVE_SESSIONS[session["session_id"]]["runtime"].traffic.default_stop_seconds == 4
        advanced = page.request.post(studio_origin + "/api/live/advance", data={
            "session_id": session["session_id"], "delta_minutes": 20, "max_events": 50000,
        })
        assert advanced.ok, advanced.text()
        log = advanced.json()["events"]
        begin_index = next(i for i, row in enumerate(log) if row["event"] == "TRAFFIC_CONTROL_STOP_BEGIN")
        begin = log[begin_index]
        end = next(row for row in log[begin_index:] if row["event"] == "TRAFFIC_CONTROL_STOP_COMPLETE"
                   and row["worker_id"] == begin["worker_id"])
        arrival_edge = next(row for row in reversed(log[:begin_index]) if row["event"] == "EDGE_ENTER"
                            and row["worker_id"] == begin["worker_id"])
        assert arrival_edge["to_node"] == begin["node_id"] == control["node_id"]
        distance = next(edge["distance_ft"] for edge in session["scenario"]["physical_network"]["edges"]
                        if edge["id"] == arrival_edge["edge_id"])
        assert distance / arrival_edge["duration_sec"] <= 2 * 1.46667 + 1e-9
        assert abs((end["time_min"] - begin["time_min"]) * 60 - 4) < 0.001
        assert abs(arrival_edge["end_min"] - begin["time_min"]) < 0.000001
        assert begin["job_id"] and end["job_id"] == begin["job_id"]
        simulation = browser.new_page()
        simulation.goto(studio_origin + "/simulation")
        pw.expect(simulation.locator("#trafficPolicyRun")).to_contain_text("4 sec")
        pw.expect(simulation.locator("#svg")).to_have_attribute("viewBox", "0 0 1200 700")
        marker = simulation.get_by_role("button", name="STOP Receiving STOP")
        pw.expect(marker).to_have_attribute("transform", "translate(50 50)")
        simulation.route("**/api/live/advance", lambda route: route.abort())
        simulation.locator("#reset").click()
        pw.expect(simulation.locator("#simstatus")).to_contain_text("DES failed")
        pw.expect(marker).to_be_visible()
        simulation.unroute("**/api/live/advance")
        marker.click()
        pw.expect(simulation.locator("#trafficControlInspector")).to_contain_text(control["node_id"])
        simulation.locator("#showTrafficControls").uncheck()
        pw.expect(marker).to_have_count(0)
        simulation.locator("#showTrafficControls").check()
        pw.expect(marker).to_have_count(1)
        page.locator("#trafficPolicy .trafficPointCore").click()
        page.locator("#tcpEnabled").uncheck()
        page.locator("#applyBtn").click()
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        simulation.reload()
        pw.expect(simulation.locator("#trafficControlFreshness")).to_contain_text("Stale applied traffic controls")
        page.locator("#applySimulationBtn").click()
        pw.expect(page.locator("#applySimulationBtn")).to_have_text("Applied ✓")
        simulation.reload()
        pw.expect(simulation.locator("#trafficControlFreshness")).to_contain_text("match saved project")
        pw.expect(marker).to_have_count(0)
        simulation.close()
        page.route("**/api/designer/runtime/apply", lambda route: route.fulfill(status=500, json={"error": "Injected"}))
        page.locator("#applySimulationBtn").click()
        pw.expect(page.locator("#applySimulationBtn")).to_have_text("Apply failed")
        page.unroute("**/api/designer/runtime/apply")
        blocked = tmp_path / "not-a-directory"
        blocked.write_text("injected failure", encoding="utf-8")
        with monkeypatch.context() as patch:
            patch.setattr(appmod, "PERSISTENT_DATA_ROOT", blocked)
            page.locator("#tpStopSeconds").fill("0")
            page.locator("#saveTrafficPolicyBtn").click()
            pw.expect(page.locator("#dirtyLabel")).to_contain_text("Project storage is unavailable")
        diagnostics = page.locator("#trafficPolicyDiagnostics")
        diagnostics.locator("summary").click()
        pw.expect(diagnostics).to_contain_text("Project storage is unavailable")
        assert "Server application failed" in diagnostics.inner_text()
        assert "0 s" in page.locator("#trafficPolicyStatus").inner_text()
        with page.expect_download() as download:
            page.locator("#exportTrafficDiagnosticsBtn").click()
        report = json.loads(download.value.path().read_text(encoding="utf-8"))
        assert report["persistence_backend"] == "Server (SQLite)"
        assert report["stages"]["Committed"]["junction_stop_seconds"] == 0
        assert report["stages"]["Persisted"]["junction_stop_seconds"] == 4
        assert report["stages"]["Applied"]["junction_stop_seconds"] == 4
        assert report["stale_or_unapplied"]
        assert report["save_attempts"] == 1
        assert report["last_save_attempt"] and report["last_successful_save"] is None
        assert "injected" not in json.dumps(report).lower()
        page.evaluate("project.testCycle = project")
        page.locator("#saveTrafficPolicyBtn").click()
        pw.expect(diagnostics).to_contain_text("Could not save or confirm the server project (TypeError)")
        page.evaluate("delete project.testCycle")
        page.locator("#saveTrafficPolicyBtn").click()
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        page.reload()
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        pw.expect(page.locator("#tpStopSeconds")).to_have_value("0")
        page.locator("#tpStopSeconds").fill("-1")
        page.locator("#saveTrafficPolicyBtn").click()
        pw.expect(page.locator("#trafficPolicyFeedback")).to_contain_text("Enter nonnegative")
        assert page.evaluate("activeWarehouse().layout.traffic_policies.junction_stop_seconds") == 0
        older_layout = portfolio["warehouses"][0]["layout"]
        del older_layout["traffic_policies"]
        legacy = tmp_path / "legacy.warehouse.json"
        legacy.write_text(json.dumps(older_layout), encoding="utf-8")
        page.locator("#jsonFile").set_input_files(legacy)
        page.wait_for_function("!changingProject && project.warehouses.length === 1")
        assert page.locator("#tpSeparation").input_value() == "0"
        assert page.evaluate("model.paths[0].points") == older_layout["paths"][0]["points"]
        assert page.evaluate("model.racks[0].bins.length") == 1
        browser.close()


def canvas_point(page, x, y):
    return page.locator("#canvas").evaluate("""(canvas, [x, y]) => {
        const p = new DOMPoint(px(x), px(y)).matrixTransform(canvas.getScreenCTM());
        return [p.x, p.y];
    }""", [x, y])


def draw_parking_zone(page, expect, start, end):
    before = page.evaluate("model.parking_zones?.length || 0")
    preview = page.locator("#parkingLayer [data-parking-zone-preview]")
    page.locator("#placeParkingZone").click()
    page.mouse.move(*canvas_point(page, *start))
    page.mouse.down()
    page.mouse.move(*canvas_point(page, *end), steps=6)
    expect(preview).to_be_visible()
    assert page.evaluate("model.parking_zones?.length || 0") == before
    page.mouse.up()
    expect(preview).to_have_count(0)
    assert page.evaluate("model.parking_zones.length") == before + 1


def test_draw_forklift_access_from_parking_outline_to_main_path(studio_origin, tmp_path):
    pw = pytest.importorskip("playwright.sync_api")
    chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
    with pw.sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        page = browser.new_page()
        page.goto(studio_origin + "/designer")
        portfolio = page.evaluate("""() => {
            const warehouse = blankWarehouse('Parking access');
            warehouse.layout.canvas.feet_per_px = 1;
            warehouse.layout.paths.push({id:'main',name:'Main',points:[[40,50],[74.4,50],[75.6,50],[120,50]],
                modes:['forklift'],direction:'both',width_ft:4,capacity:1,enabled:true});
            warehouse.supply.physical_profiles = {forklift:{envelope_model:'centered_maximum',length_ft:6,width_ft:3}};
            return {...project,id:'parking-access',active_warehouse_id:warehouse.id,warehouses:[warehouse]};
        }""")
        imported = tmp_path / "parking-access.warehouse.json"
        imported.write_text(json.dumps(portfolio), encoding="utf-8")
        page.locator("#jsonFile").set_input_files(imported)
        page.wait_for_function("!changingProject && project.id === 'parking-access'")
        page.locator("#parkingTools > summary").click()
        draw_parking_zone(page, pw.expect, (55, 80), (95, 110))
        page.locator("#drawParkingAccessPath").click()
        page.mouse.click(*canvas_point(page, 75, 80))
        page.mouse.click(*canvas_point(page, 75, 50))
        assert page.evaluate("draft.length") == 2
        page.keyboard.press("Escape")
        assert page.evaluate("draft.length") == 0
        assert page.evaluate("model.paths[0].points.length") == 4
        page.mouse.click(*canvas_point(page, 75, 80))
        page.mouse.click(*canvas_point(page, 75, 50))
        page.keyboard.press("Enter")
        assert page.evaluate("model.paths.length") == 2
        assert page.evaluate("""() => {
            const g = graph(), spur = model.paths[1].id;
            const main = new Set(g.edges.filter(e=>e.path_id==='main').flatMap(e=>[e.from,e.to]));
            return g.nodes.some(node => main.has(node.id) && Math.hypot(node.x_ft-75,node.y_ft-50)<1.5 &&
                g.edges.some(e=>e.path_id===spur && e.modes.includes('forklift') &&
                    (e.from===node.id || e.to===node.id)));
        }""")
        page.locator("#objectList").get_by_text("Parking zone 1 (parking zone)", exact=True).click()
        page.locator("#connectParkingZone").click()
        page.mouse.click(*canvas_point(page, 75, 80))
        page.wait_for_function("parkingReport?.zones[0]?.executable_capacity >= 1")
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        page.reload()
        page.wait_for_function("parkingReport?.zones[0]?.executable_capacity >= 1")
        assert page.evaluate("model.paths.length") == 2
        # Older Designer versions stored the spur without inserting its main-path junction.
        legacy = page.evaluate("""() => {
            const copy = structuredClone(project), layout = copy.warehouses[0].layout;
            copy.id = 'legacy-parking-spur';
            layout.paths[0].points = [[40,50],[74.4,50],[75.6,50],[120,50]];
            layout.paths[1].points[layout.paths[1].points.length-1] = [75,50];
            return copy;
        }""")
        imported.write_text(json.dumps(legacy), encoding="utf-8")
        page.locator("#jsonFile").set_input_files(imported)
        page.wait_for_function("!changingProject && project.id==='legacy-parking-spur' && parkingReport?.zones[0]?.executable_capacity >= 1")
        assert page.evaluate("model.paths[0].points.length") == 4
        browser.close()


def test_designer_connects_zone_once_and_persists_derived_bays(studio_origin, tmp_path):
    pw = pytest.importorskip("playwright.sync_api")
    chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
    with pw.sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(studio_origin + "/designer")
        portfolio = page.evaluate("""() => {
            const warehouse = blankWarehouse('Parking connection');
            warehouse.layout.canvas.feet_per_px = 1;
            warehouse.layout.paths.push({id:'main',name:'Main',points:[[50,50],[100,50]],
                modes:['forklift'],direction:'both',width_ft:4,capacity:1,enabled:true});
            warehouse.supply.physical_profiles = {forklift:{envelope_model:'centered_maximum',length_ft:6,width_ft:3}};
            return {...project,id:'connected-parking',active_warehouse_id:warehouse.id,warehouses:[warehouse]};
        }""")
        imported = tmp_path / "connected-parking.warehouse.json"
        imported.write_text(json.dumps(portfolio), encoding="utf-8")
        page.locator("#jsonFile").set_input_files(imported)
        page.wait_for_function("!changingProject && project.id === 'connected-parking'")
        page.locator("#parkingTools > summary").click()
        draw_parking_zone(page, pw.expect, (33, 53), (67, 75))
        page.locator("#connectParkingZone").click()
        page.mouse.click(*canvas_point(page, 50, 50))
        page.wait_for_function("parkingReport?.zones[0]?.executable_capacity >= 2")
        pw.expect(page.locator("[data-parking-entrance]")).to_have_count(1)
        pw.expect(page.locator('#parkingLayer [data-parking-preview="true"]').first).to_be_visible()
        initial = page.evaluate("parkingReport.compiled.map(bay=>bay.node_id)")
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        page.reload()
        page.wait_for_function("parkingReport?.zones[0]?.executable_capacity >= 2")
        assert page.evaluate("parkingReport.compiled.map(bay=>bay.node_id)") == initial
        with page.expect_download() as download:
            page.locator("#saveBtn").click()
        exported = tmp_path / "connected-export.warehouse.json"
        download.value.save_as(exported)
        layout = json.loads(exported.read_bytes())["warehouses"][0]["layout"]
        assert layout["parking_zones"][0]["access"]["path_id"] == "main"
        assert not layout.get("parking_positions")
        assert [row["node_id"] for row in layout["travel_graph"]["parking"]["compiled"]] == initial
        assert not errors
        browser.close()


def test_parking_designer_edit_history_and_portable_project(studio_origin, tmp_path):
    pw = pytest.importorskip("playwright.sync_api")
    chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
    with pw.sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(studio_origin + "/designer")
        project_file = tmp_path / "two-warehouses.warehouse.json"
        portfolio = page.evaluate("""() => {
            const one = blankWarehouse('Primary'), two = blankWarehouse('Secondary');
            Object.assign(one.layout.canvas,{width_px:1000,height_px:650,width_ft:1000,height_ft:650,feet_per_px:1});
            one.layout.paths.push({id:'main',name:'Main',points:[[50,50],[100,50]],
                modes:['forklift'],direction:'both',width_ft:4,capacity:1,enabled:true});
            return {...project,id:'parking-portability',active_warehouse_id:one.id,warehouses:[one,two]};
        }""")
        project_file.write_text(json.dumps(portfolio), encoding="utf-8")
        page.locator("#jsonFile").set_input_files(project_file)
        page.wait_for_function("!changingProject && project.id === 'parking-portability'")
        page.locator("#parkingTools > summary").click()

        draw_parking_zone(page, pw.expect, (39, 41), (65, 67))
        editor = page.locator("#parkingEditor")
        editor.get_by_label("Name", exact=True).fill("Receiving bays")
        editor.get_by_label("Name", exact=True).press("Tab")
        page.locator("#parkingTools details > summary").click()
        wizard = page.locator("#parkingWizard")
        wizard.locator('[name="count"]').fill("2")
        wizard.locator('[name="y"]').fill("54")
        wizard.locator('[name="zone"]').select_option(label="Receiving bays")
        node = page.evaluate("graph().nodes.find(node=>node.x_ft===50 && node.y_ft===50).id")
        wizard.locator('[name="node"]').fill(node)
        wizard.get_by_role("button", name="Preview positions").click()
        page.locator("#commitParkingPreview").click()
        editor.get_by_label("Name", exact=True).fill("P-A")
        editor.get_by_label("Name", exact=True).press("Tab")
        editor.get_by_label("Enabled", exact=True).uncheck()
        page.locator("#compileParking").click()
        pw.expect(page.locator("#parkingFeedback")).to_contain_text("Compiled 1")
        page.locator("#placeParkingPosition").click()
        page.mouse.click(*canvas_point(page, 82, 63))
        page.locator("#compileParking").click()
        pw.expect(page.locator("#parkingFeedback")).to_contain_text("disconnected 1")
        editor.get_by_role("button", name="Delete parking position").click()
        page.locator("#undoActionBtn").click()
        assert page.evaluate("model.parking_positions.length") == 3
        page.locator("#redoActionBtn").click()
        assert page.evaluate("model.parking_positions.length") == 2
        page.locator("#objectList").get_by_text("P-A (parking position)").click()
        pw.expect(editor.get_by_label("Enabled", exact=True)).not_to_be_checked()
        editor.get_by_label("Dedicated resource ID").fill("FORKLIFT-001")
        editor.get_by_label("Dedicated resource ID").press("Tab")
        page.locator("#parkingIdleStrategy").select_option("RETURN_TO_HOME")
        first, second = (item["id"] for item in portfolio["warehouses"])
        page.locator("#warehouseSelect").select_option(second)
        pw.expect(page.locator("#parkingLayer [data-parking-id]")).to_have_count(0)
        page.locator("#warehouseSelect").select_option(first)
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        page.reload()
        pw.expect(page.locator("#parkingLayer [data-parking-id]")).to_have_count(3)
        assert page.locator("#parkingIdleStrategy").input_value() == "RETURN_TO_HOME"
        with page.expect_download() as download:
            page.locator("#saveBtn").click()
        exported = tmp_path / "parking-export.warehouse.json"
        download.value.save_as(exported)
        saved_warehouse = json.loads(exported.read_bytes())["warehouses"][0]
        saved = saved_warehouse["layout"]
        assert saved_warehouse["supply"]["parking_idle_strategy"] == "RETURN_TO_HOME"
        assert saved["parking_positions"][0]["dedicated_resource_id"] == "FORKLIFT-001"
        assert [bay["name"] for bay in saved["parking_positions"]] == ["P-A", "Parking 2"]
        assert saved["travel_graph"]["parking"]["summary"]["compiled_positions"] == 1
        page.locator("#jsonFile").set_input_files(exported)
        page.wait_for_function("!changingProject && model.parking_positions?.length === 2")
        assert page.evaluate("activeWarehouse().supply.parking_idle_strategy") == "RETURN_TO_HOME"
        assert page.evaluate("model.parking_positions[0].dedicated_resource_id") == "FORKLIFT-001"
        assert not errors
        browser.close()


# A disposable GET read-back can exercise the operator's exact authored inputs.
if os.environ.get("WDT_PA2_ACTUAL_READBACK"):
    def test_actual_pa2_following_activation_readback(studio_origin):
        capture = json.loads(Path(os.environ["WDT_PA2_ACTUAL_READBACK"]).read_bytes())
        saved, package = capture["saved"], capture["applied"]
        pw = pytest.importorskip("playwright.sync_api")
        chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
        with pw.sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
            page = browser.new_page()
            persisted = page.request.put(studio_origin + "/api/designer/project",
                                         data={"project": saved["project"], "expected_revision": 0})
            assert persisted.ok
            assert page.request.post(studio_origin + "/api/designer/runtime/apply", data={"package": package}).ok
            workload = package["data_input"].get("source_workload") or package["data_input"]["workload"]
            imported = page.request.post(studio_origin + "/api/designer/runtime/import-workload",
                                         data={"schema": "warehouse-real-workload-v1", "tasks": workload})
            assert imported.ok, imported.text()
            page.goto(studio_origin + "/simulation")
            panel = page.locator("#followingActivation")
            pw.expect(panel).to_contain_text("42 exclusive segments", timeout=120000)
            panel.locator("summary").first.click()
            pw.expect(panel).to_contain_text("following configuration matches", timeout=30000)
            panel.locator('[data-following-path="path_k3a1su"] > summary').click()
            pw.expect(panel).to_contain_text("Set a positive maximum speed")
            pw.expect(panel).to_contain_text("Create an authored physical profile")
            page.locator("#cfgForklifts").fill("4")
            with page.expect_response("**/api/designer/live/start", timeout=120000) as response:
                page.locator("#applySupply").click()
            assert response.value.ok
            page.wait_for_function("!preparing && replay?.workers.length === 4", timeout=120000)
            session = appmod.LIVE_SESSIONS[appmod.ACTIVE_LIVE_SESSION_ID]
            assert session["runtime"].network.edges["E1226"].occupancy["enforced"] == "EXCLUSIVE_SINGLE_VEHICLE"
            assert session["scenario"]["traffic"]["physical_profiles"]["forklift"]["authored"] is False
            assert session["following_identity"]["configuration_id"] == page.request.get(
                studio_origin + "/api/designer/project",
                params={"project_id": package["project_id"], "following_only": "true"}).json()["warehouses"][package["warehouse_id"]]
            page.wait_for_function("!preparing && bufferedUntil >= 1.1", timeout=120000)
            page.evaluate("playT=1.1; selectedWorker='FORKLIFT-002'; renderAt(playT)")
            inspector = page.locator("#inspector")
            pw.expect(inspector).to_contain_text("Exclusive physical segment")
            pw.expect(inspector).to_contain_text("SEG::N0613::N0614")
            page.goto(studio_origin + "/designer?applied_runtime=1")
            page.wait_for_function("model.paths.some(path=>path.id==='path_k3a1su')", timeout=120000)
            page.locator("#validateFollowing").click()
            pw.expect(page.locator("#designerFollowingReport")).to_contain_text("42 exclusive segments", timeout=120000)
            browser.close()


# This case requires a private input outside the checkout and is opt-in.
if os.environ.get("WDT_RECOVERED_PADC_PROJECT"):
    def test_padc_generated_parking_zone_runs_six_forklifts(tmp_path):
        source = Path(os.environ["WDT_RECOVERED_PADC_PROJECT"])
        fixture = tmp_path / source.name
        shutil.copy2(source, fixture)
        project = json.loads(fixture.read_bytes())
        warehouse = next(w for w in project["warehouses"] if w["id"] == "wh_spatial_warehouse")
        layout = warehouse["layout"]
        graph = layout["travel_graph"]
        hub = next(node for node in graph["nodes"] if node["id"] == "N0618")
        path = next(edge["path_id"] for edge in graph["edges"] if edge["from"] == hub["id"]
                    and "forklift" in edge["modes"] and edge.get("path_id") and not edge.get("control_group"))
        x, y = hub["x_ft"], hub["y_ft"]
        layout["parking_zones"] = [{"id": "auto", "name": "Test parking", "x_ft": x-22, "y_ft": y-22,
                                    "width_ft": 44, "height_ft": 44, "resource_types": ["forklift"],
                                    "access": {"path_id": path, "x_ft": x, "y_ft": y}}]
        package = {**warehouse, "schema": "warehouse-simulation-runtime-v3",
                   "warehouse_id": warehouse["id"], "warehouse_name": warehouse["name"],
                   "supply": {**warehouse["supply"], "forklifts": 6, "parking_idle_strategy": "RETURN_TO_HOME",
                              "physical_profiles": {"forklift": {"envelope_model": "centered_maximum",
                                                                 "length_ft": 6, "width_ft": 3}}},
                   "data_input": {"mode": "real_wms", "ready": True,
                                  "workload": [{"to_number": f"AUTO-{i}", "source_bin": "W125312",
                                                "release_min": .1+2*i} for i in range(6)]}}
        scenario = appmod.compile_runtime_package(package)
        runtime = appmod.ConcurrentWarehouseRuntime(scenario)
        runtime.prepare(appmod.generate_orders(scenario))
        assert runtime.parking.snapshot()["counts"]["OCCUPIED"] == 6
        assert len({worker.location for worker in runtime.workers}) == 6
        runtime.advance_to(120, 300000)
        assert len(runtime.order_completed_at) == 6
        assert runtime.parking.snapshot()["counts"]["OCCUPIED"] == 6
        assert any(event["event"] == "TRAFFIC_CONTROL_STOP_COMPLETE" for event in runtime.log)
        assert all(bay["access_node_id"] == "N0618" for bay in scenario["parking"]["compiled"])

    def test_padc_parking_execution_on_studio_origin(studio_origin, tmp_path):
        source = Path(os.environ["WDT_RECOVERED_PADC_PROJECT"])
        fixture = tmp_path / source.name
        shutil.copy2(source, fixture)
        project = json.loads(fixture.read_bytes())
        warehouse = next(w for w in project["warehouses"] if w["id"] == "wh_spatial_warehouse")
        layout, supply = warehouse["layout"], warehouse["supply"]
        junction = next(node for node in layout["travel_graph"]["nodes"] if node["id"] == "N0618")
        angles = (-90, -10, 30, 80, 120, 170)
        bays = []
        for index, angle in enumerate(angles, 1):
            bay_id = f"PARK-{index:03d}"
            bays.append({"id": bay_id, "name": bay_id, "resource_types": ["forklift"],
                         "x_ft": junction["x_ft"] + 14*cos(radians(angle)),
                         "y_ft": junction["y_ft"] + 14*sin(radians(angle)),
                         "length_ft": 10, "width_ft": 5, "clearance_ft": .5,
                         "orientation_deg": angle, "access": {"node_id": junction["id"]},
                         "dedicated_resource_id": f"FORKLIFT-{index:03d}"})
        layout["parking_positions"] = bays
        supply.update(forklifts=6, parking_idle_strategy="RETURN_TO_HOME",
                      physical_profiles={"forklift": {"envelope_model": "centered_maximum",
                                                     "length_ft": 6, "width_ft": 3}})
        pw = pytest.importorskip("playwright.sync_api")
        chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
        with pw.sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            put = page.request.put(studio_origin + "/api/designer/project",
                                   data={"project": project, "expected_revision": 0}, timeout=120000)
            assert put.ok, put.text()
            get = page.request.get(studio_origin + "/api/designer/project", params={"project_id": project["id"]})
            assert get.ok
            recovered = next(w for w in get.json()["project"]["warehouses"] if w["id"] == warehouse["id"])
            assert recovered["layout"]["parking_positions"] == bays
            assert recovered["supply"]["parking_idle_strategy"] == "RETURN_TO_HOME"
            package = {**recovered, "schema": "warehouse-simulation-runtime-v3",
                       "warehouse_id": warehouse["id"], "warehouse_name": warehouse["name"]}
            assert page.request.post(studio_origin + "/api/designer/runtime/apply",
                                     data={"package": package}, timeout=120000).ok
            tasks = [{"task_id": f"PARK-WMS-{i}", "to_number": f"PARK-WMS-{i}",
                      "source_bin": "W125312", "release_min": .1 + 2*i} for i in range(6)]
            received = page.request.post(studio_origin + "/api/designer/runtime/import-workload",
                                          data={"schema": "warehouse-real-workload-v1", "tasks": tasks})
            assert received.ok, received.text()
            assert received.json()["imported_tasks"] == len(tasks)
            page.goto(studio_origin + "/simulation", timeout=120000)
            pw.expect(page.locator("#simstatus")).to_contain_text("READY", timeout=120000)
            parked = page.locator("#runtimeParking [data-parking-state=OCCUPIED]")
            pw.expect(parked).to_have_count(6)
            markers = page.locator("#workers [data-worker-id]")
            pw.expect(markers).to_have_count(6)
            assert len(set(markers.evaluate_all("nodes=>nodes.map(n=>n.getAttribute('transform'))"))) == 6
            assert {round(row) % 360 for row in page.evaluate("replay.workers.map(id=>stateAt(id,0).heading)")} == {
                angle % 360 for angle in angles}
            page.evaluate("window.firstParkingMarker = document.querySelector('#workers [data-worker-id]')")
            for speed in ("1", "5", "10", "30", "60"):
                page.locator("#speed").select_option(speed)
                before = page.evaluate("playT")
                page.locator("#run").click()
                page.wait_for_function("before => playT > before", arg=before, timeout=15000)
                page.locator("#pause").click()
            results = page.evaluate("""async () => {
                while (pumping) await new Promise(resolve=>setTimeout(resolve,25));
                const data=await post('/api/live/advance',{session_id:sessionId,
                  target_min:120,after_event_cursor:playbackCursor,max_events:200000});
                if(!acceptPlaybackUpdate(data,sessionId)) throw new Error('Rejected parking playback update');
                const returning = replay.events.find(e => e.event==='EDGE_ENTER' &&
                  e.resource_status==='RETURNING TO PARKING');
                renderAt(returning.time_min);
                const visible=stateAt(returning.worker_id,returning.time_min);
                const displayed=[visible.status,visible.operationalDestination.destination_type];
                playT=120;renderAt(playT);
                return {displayed, snapshot:data.snapshot,
                  stop:replay.events.filter(e=>e.event==='TRAFFIC_CONTROL_STOP_COMPLETE').length,
                  persistent:window.firstParkingMarker===document.querySelector('#workers [data-worker-id]')};
            }""")
            assert results["displayed"] == ["RETURNING TO PARKING", "PARKING"]
            assert results["persistent"]
            assert results["snapshot"]["tasks_completed"] == len(tasks)
            assert results["snapshot"]["parking"]["counts"]["OCCUPIED"] == 6
            assert results["snapshot"]["parking"]["metrics"]["returns_completed"] >= 6
            assert results["stop"] >= 6
            pw.expect(parked).to_have_count(6)
            page.locator("#reset").click()
            pw.expect(page.locator("#simstatus")).to_contain_text("READY", timeout=120000)
            pw.expect(parked).to_have_count(6)
            assert not errors
            browser.close()

    def test_padc_corridor_wait_at_66_seconds(studio_origin, tmp_path):
        fixture = Path(os.environ["WDT_RECOVERED_PADC_PROJECT"])
        copied = tmp_path / fixture.name
        shutil.copy2(fixture, copied)
        warehouse = next(w for w in json.loads(copied.read_bytes())["warehouses"]
                         if w["id"] == "wh_spatial_warehouse")
        rows = [{"task_id": str(i), "to_number": str(i), "source_bin": name}
                for i, name in enumerate(("W125312", "R071103"))]
        package = {**warehouse, "schema": "warehouse-simulation-runtime-v3",
                   "warehouse_id": warehouse["id"], "supply": {**warehouse["supply"], "forklifts": 2},
                   "data_input": {"mode": "real_wms", "ready": True, "workload": rows}}
        runtime = appmod.ConcurrentWarehouseRuntime(appmod.compile_runtime_package(package))
        rack_aisles = [edge for edge in runtime.network.edges.values() if edge.physical_aisle_id]
        assert rack_aisles
        assert all(runtime.traffic.gr[edge.control_group].capacity == 1 for edge in rack_aisles)
        runtime.prepare(appmod.generate_orders(runtime.cfg))
        runtime.advance_to(1.1)
        leader, follower = runtime.live_snapshot(1.1)["workers"][:2]
        wait = next(e for e in reversed(runtime.log) if e["event"] == "SEGMENT_WAIT_BEGIN"
                    and e["worker_id"] == follower["worker_id"])
        assert wait["current_owner"] == leader["worker_id"]
        assert wait["edge_id"] == leader["current_edge"]["edge_id"] == "E1226"
        assert wait["blocking_rule"] == "Exclusive physical segment"
        assert wait["from_node"] == follower["position"]["node_id"] == "N0614"
        assert wait["to_node"] == wait["leader_motion"]["to_node"] == "N0613"
        assert wait["minimum_separation_ft"] == pytest.approx(6.56168)
        assert follower["position"]["y"] - leader["position"]["y"] == pytest.approx(129.511, abs=.01)
        runtime.advance_to(2)
        grant = next(e for e in runtime.log if e["event"] == "SEGMENT_GRANTED"
                     and e["worker_id"] == follower["worker_id"] and e["edge_id"] == wait["edge_id"])
        assert grant["wait_min"] * 60 == pytest.approx(32.965, abs=.002)

        pw = pytest.importorskip("playwright.sync_api")
        chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
        with pw.sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
            page = browser.new_page()
            page.set_default_timeout(120000)
            page.set_default_navigation_timeout(120000)
            page_errors = []
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            assert page.request.post(studio_origin + "/api/designer/runtime/apply", data={"package": package}).ok
            assert page.request.post(studio_origin + "/api/designer/runtime/import-workload",
                                     data={"schema": "warehouse-real-workload-v1", "tasks": rows}).ok
            page.goto(studio_origin + "/simulation")
            page.wait_for_function("""(bufferedUntil >= 1.1 && !preparing) ||
                                   /failed|blocked/i.test(document.getElementById('simstatus').textContent)""")
            assert page.evaluate("bufferedUntil >= 1.1 && !preparing"), (
                page.locator("#simstatus").inner_text(), page_errors)
            page.evaluate("playT=1.1; selectedWorker='FORKLIFT-002'; renderAt(playT)")
            inspector = page.locator("#inspector")
            for value in ("Exclusive physical segment", wait["segment_id"], leader["worker_id"],
                          "129.5 ft", "24 s", "Footprint clearance: unavailable"):
                pw.expect(inspector).to_contain_text(value)
            page.goto(studio_origin + "/designer")
            page.locator("#jsonFile").set_input_files(copied)
            page.wait_for_function("!changingProject && activeWarehouse().id === 'wh_spatial_warehouse'")
            profile = page.locator("#physicalProfileForm")
            profile.locator("xpath=../summary").click()
            profile_id = profile.locator('[name="profile_id"]')
            profile_id.fill("test-centered-envelope")
            profile_id.press("Tab")
            pw.expect(profile.locator('[name="front_overhang_ft"]')).to_be_hidden()
            profile.locator('[name="length_ft"]').fill("6")
            profile.locator('[name="width_ft"]').fill("3")
            profile.get_by_role("button", name="Save physical profile").click()
            page.wait_for_function("activeWarehouse().supply.physical_profiles?.['test-centered-envelope']?.length_ft === 6")
            profile_id.fill("forklift")
            profile_id.press("Tab")
            profile.locator('[name="envelope_model"]').select_option("custom")
            profile.locator('[name="profile_name"]').fill("PA2 validation profile")
            for key, value in {"length_ft": 4, "width_ft": 4, "front_overhang_ft": 1,
                               "rear_overhang_ft": 6, "loaded_rear_ft": 2, "loaded_width_ft": 3}.items():
                profile.locator(f'[name="{key}"]').fill(str(value))
            validation = profile.locator("#physicalProfileValidation")
            pw.expect(validation).to_contain_text("Front 1 ft + rear 6 ft = 7 ft")
            pw.expect(validation).to_contain_text("Loaded rear reach (2 ft)")
            pw.expect(validation).to_contain_text("Loaded width (3 ft)")
            pw.expect(validation).to_contain_text("Required for following: Response delay")
            pw.expect(profile.locator('[name="length_ft"]')).to_have_attribute("aria-invalid", "true")
            with page.expect_response("**/api/designer/physical-profile/validate?*"):
                profile.get_by_role("button", name="Save physical profile").click()
            pw.expect(profile.locator('[name="length_ft"]')).to_be_focused()
            assert page.evaluate("activeWarehouse().supply.physical_profiles?.forklift?.length_ft ?? null") is None
            for key, value in {"length_ft":8, "width_ft":3, "front_overhang_ft":5, "rear_overhang_ft":3,
                               "loaded_front_ft":6, "loaded_rear_ft":3, "loaded_width_ft":3,
                               "max_speed_ft_s":4, "accel_ft_s2":2, "service_decel_ft_s2":2,
                               "turn_speed_ft_s":2, "response_delay_s":1, "minimum_clearance_ft":2}.items():
                profile.locator(f'[name="{key}"]').fill(str(value))
            profile.get_by_role("button", name="Save physical profile").click()
            page.wait_for_function("activeWarehouse().supply.physical_profiles?.forklift?.length_ft === 8")
            pw.expect(validation).to_contain_text("Physical profile passed validation.")
            page.evaluate("select(model.paths.find(path=>path.id==='path_k3a1su'))")
            occupancy = page.locator("#pathOccupancyForm")
            occupancy.locator("xpath=../summary").click()
            occupancy.locator('[name="mode"]').select_option("SAME_DIRECTION_FOLLOWING")
            occupancy.locator('[name="corridor_width_ft"]').fill("4")
            occupancy.locator('[name="max_speed_ft_s"]').fill("4")
            occupancy.get_by_role("button", name="Save path occupancy").click()
            pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server", timeout=120000)
            page.reload()
            page.wait_for_function("model.paths.some(p=>p.occupancy?.mode==='SAME_DIRECTION_FOLLOWING')")
            with page.expect_download() as downloaded:
                page.locator("#saveBtn").click()
            exported = tmp_path / "occupancy-export.warehouse.json"
            downloaded.value.save_as(exported)
            reloaded = json.loads(exported.read_bytes())["warehouses"][0]
            assert reloaded["supply"]["physical_profiles"]["forklift"]["width_ft"] == 3
            centered = reloaded["supply"]["physical_profiles"]["test-centered-envelope"]
            assert centered["envelope_model"] == "centered_maximum" and centered["width_ft"] == 3
            assert "front_overhang_ft" not in centered
            assert any(e.get("occupancy", {}).get("mode") == "SAME_DIRECTION_FOLLOWING"
                       for e in reloaded["layout"]["travel_graph"]["edges"] if e.get("path_id") == "path_k3a1su")
            page.locator("#jsonFile").set_input_files(exported)
            page.wait_for_function("!changingProject && model.paths.some(p=>p.occupancy?.mode==='SAME_DIRECTION_FOLLOWING')")
            assert page.evaluate("activeWarehouse().supply.physical_profiles.forklift.loaded_front_ft") == 6
            # Retain the reference graph for the exact E1226 replay.
            configured = {**package, "supply": reloaded["supply"],
                          "layout": {**package["layout"], "paths": reloaded["layout"]["paths"]}}
            scenario = appmod.compile_runtime_package(configured)
            edge = next(e for e in scenario["physical_network"]["edges"] if e["id"] == "E1226")
            assert edge["occupancy"]["compiled"] == "SAME_DIRECTION_FOLLOWING"
            assert edge["occupancy"]["enforced"] == "EXCLUSIVE_SINGLE_VEHICLE"
            assert all(e.get("occupancy", {}).get("enforced", "EXCLUSIVE_SINGLE_VEHICLE") ==
                       "EXCLUSIVE_SINGLE_VEHICLE" for e in scenario["physical_network"]["edges"] if e["control_group"])
            replay = appmod.ConcurrentWarehouseRuntime(scenario)
            replay.prepare(appmod.generate_orders(scenario))
            replay.advance_to(40, 100000)
            assert replay.network.edges["E1226"].occupancy["enforced"] == "SAME_DIRECTION_FOLLOWING"
            assert len(replay.order_completed_at) == 2
            entries = [e for e in replay.log if e["event"] == "FOLLOWING_ENTRY" and e["edge_id"] == "E1226"]
            assert [e["worker_id"] for e in entries] == ["FORKLIFT-001", "FORKLIFT-002"]
            exits = [e for e in replay.log if e["event"] == "FOLLOWING_EXIT"
                     and e["corridor_id"] == entries[0]["corridor_id"]]
            assert entries[1]["time_min"] < exits[0]["time_min"]
            assert not any(e["event"] == "SEGMENT_WAIT" and e["edge_id"] == "E1226" for e in replay.log)
            assert replay.traffic.following.minimum_gap[entries[0]["corridor_id"]] >= 6.56168
            stop_rows = [e for e in replay.log if e["event"] == "TRAFFIC_CONTROL_STOP_BEGIN"
                         and e["node_id"] == "N0613"]
            assert {e["worker_id"] for e in stop_rows} == {"FORKLIFT-001", "FORKLIFT-002"}
            assert all(e["stop_seconds"] == 4 for e in stop_rows)
            from copy import deepcopy
            baseline_cfg = deepcopy(scenario)
            for physical_edge in baseline_cfg["physical_network"]["edges"]:
                if "occupancy" in physical_edge:
                    physical_edge["occupancy"]["compiled"] = "EXCLUSIVE_SINGLE_VEHICLE"
            baseline = appmod.ConcurrentWarehouseRuntime(baseline_cfg)
            baseline.prepare(appmod.generate_orders(baseline_cfg))
            baseline.advance_to(40, 100000)
            assert len(baseline.order_completed_at) == 2
            comparison = {"exclusive": baseline.summary(), "following": replay.summary(), "entries": entries,
                          "exits": exits, "stops": stop_rows}
            (tmp_path / "padc-following-comparison.json").write_text(json.dumps(comparison), encoding="utf-8")
            bins = list({b["access_node"]: b["bin_name"] for b in scenario["task_generation"]["bin_catalog"]}.values())
            names = ["W125312", "R071103", *bins[::max(1, len(bins)//10)][:10]]
            fleet_results = {}
            for fleet in (2, 4, 6):
                workload = [{"to_number": str(i), "source_bin": b, "release_min": (i//2)*4}
                            for i, b in enumerate(names)]
                candidate = {**configured, "supply": {**configured["supply"], "forklifts": fleet},
                             "data_input": {"mode": "real_wms", "ready": True, "workload": workload}}
                run = appmod.ConcurrentWarehouseRuntime(appmod.compile_runtime_package(candidate))
                run.prepare(appmod.generate_orders(run.cfg))
                run.advance_to(180, 300000)
                assert len(run.order_completed_at) == len(workload), (fleet, run.summary())
                assert run.traffic.following.moves
                aisle_entries = [e for e in run.log if e["event"] == "CONTROL_AISLE_ENTER"]
                assert aisle_entries and max(e["occupancy"] for e in aisle_entries) == 1
                assert min(run.traffic.following.minimum_gap.values(), default=float("inf")) >= 6.56168
                assert not any(e["event"] == "FOLLOWING_CLEARANCE_VIOLATION" for e in run.log)
                fleet_results[fleet] = run.summary()
            (tmp_path / "padc-following-fleets.json").write_text(json.dumps(fleet_results), encoding="utf-8")
            contention_rows = [{"to_number":str(i), "source_bin":name}
                               for i, name in enumerate(("W121603", "W123512"))]
            contention = {**configured, "data_input":{
                "mode":"real_wms", "ready":True, "workload":contention_rows}}
            aisle_run = appmod.ConcurrentWarehouseRuntime(appmod.compile_runtime_package(contention))
            aisle_run.prepare(appmod.generate_orders(aisle_run.cfg))
            aisle_run.advance_to(40, 100000)
            assert len(aisle_run.order_completed_at) == 2
            aisle_events = [e for e in aisle_run.log if e.get("control_group") == "AISLE::PA::W::A12"]
            waits = [e for e in aisle_events if e["event"] == "AISLE_WAIT_BEGIN"]
            assert waits and waits[0]["current_owner"] == "FORKLIFT-001"
            assert waits[0]["worker_id"] == "FORKLIFT-002"
            release = next(e for e in aisle_events if e["event"] == "CONTROL_AISLE_EXIT")
            entry = next(e for e in aisle_events if e["event"] == "CONTROL_AISLE_ENTER"
                         and e["worker_id"] == "FORKLIFT-002")
            assert waits[0]["time_min"] < release["time_min"] <= entry["time_min"]
            assert all(e["occupancy"] == 1 for e in aisle_events if e["event"] == "CONTROL_AISLE_ENTER")
            assert page.request.post(studio_origin + "/api/designer/runtime/apply", data={"package": configured}).ok
            assert page.request.post(studio_origin + "/api/designer/runtime/import-workload",
                                     data={"schema": "warehouse-real-workload-v1", "tasks": rows}).ok
            page.goto(studio_origin + "/simulation")
            page.wait_for_function("bufferedUntil >= 1.1 && !preparing", timeout=120000)
            page.evaluate("playT=1.1; selectedWorker='FORKLIFT-002'; renderAt(playT)")
            pw.expect(page.locator("#inspector")).to_contain_text("Following corridor")
            activation = page.locator("#followingActivation")
            activation.locator("summary").first.click()
            corridor = activation.locator('[data-following-path="path_k3a1su"]')
            corridor.locator("summary").click()
            whole_path = corridor.get_by_role("button", name="Show entire Travel Path 41")
            whole_path.click()
            pw.expect(page.locator('[data-following-highlight-path="path_k3a1su"]')).to_have_count(1)
            pw.expect(page.locator("[data-following-highlight-edge]")).to_have_count(0)
            edge_button = corridor.get_by_role("button", name="E1226", exact=False)
            pw.expect(edge_button).to_contain_text("Toward")
            edge_button.click()
            pw.expect(edge_button).to_have_attribute("aria-pressed", "true")
            highlight = page.locator('[data-following-highlight-edge="E1226"] line')
            assert highlight.evaluate("""line => ['x1','y1','x2','y2'].map(key=>+line.getAttribute(key))""") == page.evaluate(
                "['N0614','N0613'].flatMap(id => [nodeMap.get(id).x,nodeMap.get(id).y])")
            page.evaluate("updateFollowingActivation(lastFollowingSnapshot)")
            pw.expect(edge_button).to_be_focused()
            pw.expect(highlight).to_have_count(1)
            edge_button.click()
            pw.expect(highlight).to_have_count(0)
            with page.expect_response("**/api/designer/live/start", timeout=120000) as reset_response:
                page.locator("#applySupply").click()
            assert reset_response.value.ok
            page.wait_for_function("!preparing && bufferedUntil >= 1.1", timeout=120000)
            reset_session = appmod.LIVE_SESSIONS[appmod.ACTIVE_LIVE_SESSION_ID]
            assert reset_session["scenario"]["traffic"]["physical_profiles"]["forklift"]["loaded_front_ft"] == 6
            assert reset_session["runtime"].network.edges["E1226"].occupancy["enforced"] == "SAME_DIRECTION_FOLLOWING"
            page.evaluate("playT=1.1; selectedWorker='FORKLIFT-002'; renderAt(playT)")
            for speed in ("1", "5", "10", "60"):
                page.locator("#speed").select_option(speed)
                cursor = page.evaluate("playT")
                page.locator("#run").click()
                page.wait_for_function("t => playT > t", arg=cursor)
                page.locator("#pause").click()
                report = page.evaluate("resourceDiagnosticReport()")
                assert report["status_mismatches"] == report["unexpected_removals"] == report["discontinuities"] == 0
            browser.close()

    def test_padc_six_forklift_playback(studio_origin, tmp_path):
        fixture = Path(os.environ["WDT_RECOVERED_PADC_PROJECT"])
        copy = tmp_path / fixture.name
        shutil.copy2(fixture, copy)
        project = json.loads(copy.read_bytes())
        warehouse = next(w for w in project["warehouses"] if w["id"] == "wh_spatial_warehouse")
        package = {**warehouse, "schema": "warehouse-simulation-runtime-v3",
                   "warehouse_id": warehouse["id"], "warehouse_name": warehouse["name"],
                   "supply": {**warehouse["supply"], "forklifts": 6}}
        scenario = appmod.compile_runtime_package(package)
        bins = list({row["access_node"]: row for row in scenario["task_generation"]["bin_catalog"]}.values())
        sample = bins[::max(1, len(bins)//17)][:18]
        # Generated SAP-shaped rows exercise the real WMS input path on actual rack locations.
        rows = [{"task_id": f"PLAYBACK-{i}", "to_number": f"PLAYBACK-{0 if i == 1 else i}",
                 "source_bin": row["bin_name"], "release_min": 162 if i >= len(sample)-6 else .15}
                for i, row in enumerate(sample)]
        pw = pytest.importorskip("playwright.sync_api")
        chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
        with pw.sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
            page = browser.new_page()
            page.goto(studio_origin + "/travel-path-designer")
            page.locator("#jsonFile").set_input_files(copy)
            page.wait_for_function("!changingProject && activeWarehouse().id === 'wh_spatial_warehouse'",
                                   timeout=120000)
            pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server", timeout=120000)
            page.locator("#parkingTools > summary").click()
            page.evaluate("fitBounds(px(275),px(33),px(24),px(43))")
            draw_parking_zone(page, pw.expect, (280, 37), (296, 72))
            zone = page.evaluate("model.parking_zones.at(-1).id")
            page.locator("#parkingTools details > summary").click()
            wizard = page.locator("#parkingWizard")
            for name, value in (("x", "288.329"), ("y", "42.588"), ("node", "N0001")):
                wizard.locator(f'[name="{name}"]').fill(value)
            wizard.locator('[name="zone"]').select_option(zone)
            wizard.get_by_role("button", name="Preview positions").click()
            pw.expect(page.locator("#parkingLayer [data-parking-id]")).to_have_count(7)
            assert page.evaluate("!model.parking_positions?.length")
            page.locator("#commitParkingPreview").click()
            pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server", timeout=120000)
            page.reload()
            pw.expect(page.locator("#parkingLayer [data-parking-id]")).to_have_count(7, timeout=120000)
            package["layout"]["parking_positions"] = page.evaluate("model.parking_positions")
            package["layout"]["parking_zones"] = page.evaluate("model.parking_zones")
            parking = appmod.compile_runtime_package(package)["parking"]
            assert parking["summary"]["capacity"]["forklift"] == 6, parking["positions"]
            assert parking["summary"]["shortage"]["forklift"] == 0
            assert parking["zones"][0]["id"] == zone and parking["zones"][0]["capacity"] == 6
            assert {bay["access_node_id"] for bay in parking["compiled"]} == {"N0001"}
            assert len({bay["node_id"] for bay in parking["compiled"]}) == 6
            network = appmod.ConcurrentWarehouseRuntime(appmod.compile_runtime_package(package)).network
            for bay in parking["compiled"]:
                for a, b in [(bay["node_id"], "N0001"), ("N0001", bay["node_id"])]:
                    route, _, distance = network.shortest_path(a, b, "forklift")
                    assert route == [a, b] and distance > 0
            (tmp_path / "padc-parking-report.json").write_text(json.dumps(parking, indent=2), encoding="utf-8")
            assert page.request.post(studio_origin + "/api/designer/runtime/apply", data={"package": package}).ok
            assert appmod.APPLIED_DESIGNER_RUNTIME["layout"]["travel_graph"]["parking"] == parking
            imported = page.request.post(studio_origin + "/api/designer/runtime/import-workload",
                                         data={"schema": "warehouse-real-workload-v1", "tasks": rows})
            assert imported.ok, imported.text()
            assert imported.json()["imported_tasks"] == len(rows)
            page.goto(studio_origin + "/simulation")
            pw.expect(page.locator("#simstatus")).to_contain_text("READY", timeout=120000)
            markers = page.locator("#workers [data-worker-id]")
            pw.expect(markers).to_have_count(6)
            initial = markers.evaluate_all("nodes => nodes.map(n => n.getAttribute('transform'))")
            page.evaluate("""() => {
                window.sample = {routeMutations:0, labelMutations:0, frameDeltas:[], offEdgeFrames:0, started:performance.now()};
                window.routeObserver=new MutationObserver(rows=>sample.routeMutations+=rows.length);
                window.labelObserver=new MutationObserver(rows=>sample.labelMutations+=rows.length);
                routeObserver.observe(document.getElementById('routes'),{childList:true});
                labelObserver.observe(document.getElementById('workers'),{childList:true,subtree:true});
                let last=performance.now();
                requestAnimationFrame(function measure(now){
                    sample.frameDeltas.push(now-last);last=now;
                    for(const id of replay.workers){
                        const state=workerStates.get(id), pose=workerPoseState.get(id), edge=state?.leg;
                        if(!edge||!pose||state.waitingNode)continue;
                        const expected=travelPosition(edge,playT);
                        if(Math.hypot(expected.x-pose.x,expected.y-pose.y)>.002)sample.offEdgeFrames++;
                    }
                    if(now-sample.started<6000)requestAnimationFrame(measure);
                });
                window.initialMarkers=[...document.querySelectorAll('#workers [data-worker-id]')];
            }""")
            page.locator("#speed").select_option("5")
            page.locator("#run").click()
            page.wait_for_function("performance.now()-sample.started>=6100")
            page.locator("#pause").click()
            sample_result = page.evaluate("""() => {
                const sorted=sample.frameDeltas.slice().sort((a,b)=>a-b);
                const seconds=sample.frameDeltas.reduce((a,b)=>a+b,0)/1000;
                return {frames:sorted.length,fps:sorted.length/seconds,p95_ms:sorted[Math.floor(sorted.length*.95)],
                    route_mutations:sample.routeMutations,label_mutations:sample.labelMutations,
                    off_edge_frames:sample.offEdgeFrames,
                    cursor:playT,events:replay.events.length,
                    stable:initialMarkers.every(node=>node.isConnected)};
            }""")
            (tmp_path / "padc-playback-performance.json").write_text(
                json.dumps({"initial": initial, **sample_result}, indent=2), encoding="utf-8")
            assert all(initial), "Initialized resources lack their authoritative starting transform"
            assert sample_result["stable"]
            assert sample_result["off_edge_frames"] == 0
            assert sample_result["label_mutations"] < 250
            assert sample_result["route_mutations"] == 0
            destinations = page.evaluate("""() => replay.workers.flatMap(id => {
                const active = workerStates.get(id)?.operationalDestination;
                if (!active) return [];
                const latest = workerStreams.get(id).filter(event =>
                    event.time_min <= playT && event.event === 'TRAVEL_BEGIN').at(-1);
                return [{id, active, event:latest?.operational_destination,
                    label:workerEls.get(id).destination.textContent}];
            })""")
            assert destinations, "PADC playback must show live operational destinations"
            for row in destinations:
                assert row["active"] == row["event"]
                assert row["label"] == row["active"]["destination_label"]
            (tmp_path / "padc-destination-evidence.json").write_text(
                json.dumps(destinations, indent=2), encoding="utf-8")
            paused = markers.evaluate_all("nodes => nodes.map(n => n.getAttribute('transform'))")
            page.wait_for_timeout(200)
            assert markers.evaluate_all("nodes => nodes.map(n => n.getAttribute('transform'))") == paused
            page.locator("#resources [data-worker]").first.click()
            selected = page.evaluate("selectedWorker")
            for mode in ("Minimal", "Detailed", "Compact"):
                page.locator("#resourceLabels").select_option(mode)
                assert page.evaluate("selectedWorker") == selected
                pw.expect(page.locator("#inspector")).to_contain_text(selected)
            for speed in ("1", "5", "10", "60"):
                page.locator("#speed").select_option(speed)
                start_time = page.evaluate("playT")
                page.locator("#run").click()
                page.wait_for_function("t => playT > t + .02", arg=start_time)
                telemetry = page.evaluate("resourceDiagnosticReport()")
                assert telemetry["status_mismatches"] == telemetry["unexpected_removals"] == 0
                for resource in telemetry["resources"]:
                    assert resource["des_status"] == resource["canvas_status"] == resource["panel_status"]
                (tmp_path / f"padc-status-{speed}x.json").write_text(json.dumps(telemetry), encoding="utf-8")
                page.locator("#pause").click()
            page.locator("#step").click()
            page.locator("#zoomIn").click()
            svg = page.locator("#svg")
            zoomed_view = svg.get_attribute("viewBox")
            box = svg.bounding_box()
            assert box
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down(button="middle")
            page.mouse.move(x+35, y+15)
            page.mouse.up(button="middle")
            assert svg.get_attribute("viewBox") != zoomed_view
            page.locator("#fitCanvas").click()
            page.wait_for_function("!pumping")
            assert page.evaluate("initialMarkers.every(node=>node.isConnected)")
            latest = page.request.get(studio_origin + "/api/live/latest").json()["snapshot"]
            original = markers.evaluate_all("nodes => nodes.map(n => n.getAttribute('transform'))")
            assert page.evaluate("""snapshot => {
                const update={session_id:sessionId,buffered_until_min:bufferedUntil,
                    event_cursor:playbackCursor,events:[],snapshot};
                const rewind=acceptPlaybackUpdate({...update,buffered_until_min:bufferedUntil-1},sessionId);
                const damaged={workers:[{worker_id:replay.workers[0],position:{x:null,y:null}}]};
                const accepted=acceptPlaybackUpdate({...update,snapshot:damaged},sessionId);
                renderAt(playT);
                return !rewind&&accepted;
            }""", latest)
            assert markers.evaluate_all("nodes => nodes.map(n => n.getAttribute('transform'))") == original
            assert page.evaluate("resourceDiagnosticReport().stale_positions.length") == 6
            assert page.evaluate("resourceDiagnosticReport().status_mismatches") == 0
            page.evaluate("""snapshot => {
                acceptPlaybackUpdate({session_id:sessionId,buffered_until_min:bufferedUntil,
                    event_cursor:playbackCursor,events:[],snapshot},sessionId);
                renderAt(playT);
            }""", latest)
            report = page.evaluate("resourceDiagnosticReport()")
            assert report["des_initialized"] == report["markers"] == len(report["received_ids"]) == 6
            assert report["duplicates"] == report["unexpected_removals"] == report["discontinuities"] == 0
            assert report["invalid_coordinates"] == report["out_of_order"] == 1
            assert not report["stale_positions"]
            assert report["position_writers"] == report["animation_loops"] == 1
            pw.expect(page.locator('[data-traffic-control-id="tcp_p2re6h"]')).to_have_count(1)
            page.locator("#resourceDiagnostics summary").click()
            with page.expect_download() as diagnostics:
                page.locator("#exportResourceDiagnostics").click()
            assert json.loads(diagnostics.value.path().read_text(encoding="utf-8"))["markers"] == 6
            # Playback packet boundaries must leave the deterministic WMS trace and throughput unchanged.
            sid = appmod.ACTIVE_LIVE_SESSION_ID
            live = appmod.LIVE_SESSIONS[sid]
            reference_runtime = appmod.ConcurrentWarehouseRuntime(deepcopy(live["scenario"]))
            reference_runtime.prepare(appmod.generate_orders(reference_runtime.cfg))
            reference_runtime.advance_to(240, max_events=200000)
            for target in (5, 15, 162.5, 240):
                advanced = page.request.post(studio_origin + "/api/live/advance", data={
                    "session_id": sid, "target_min": target, "max_events": 200000,
                    "after_event_cursor": page.evaluate("playbackCursor"),
                })
                assert advanced.ok, advanced.text()
                assert page.evaluate("data => acceptPlaybackUpdate(data, sessionId)", advanced.json())
                if target == 162.5:
                    page.evaluate("playT = bufferedUntil; renderAt(playT)")
                    page.locator("#speed").select_option("60")
                    page.locator("#run").click()
                    page.wait_for_function("playT >= 162 + 38/60")
                    page.locator("#pause").click()
                    check = page.evaluate("resourceDiagnosticReport()")
                    stopped_at = page.evaluate("playT")
                    verifier = appmod.ConcurrentWarehouseRuntime(deepcopy(live["scenario"]))
                    verifier.prepare(appmod.generate_orders(verifier.cfg))
                    verifier.advance_to(stopped_at, max_events=200000)
                    actual = {w["worker_id"]: w for w in verifier.live_snapshot()["workers"]}
                    assert check["status_mismatches"] == check["unexpected_removals"] == 0
                    assert any(w["task_id"] for w in actual.values())
                    for displayed in check["resources"]:
                        worker = actual[displayed["id"]]
                        assert displayed["status"] == worker["status"]
                        assert displayed["job"] == worker["task_id"]
                        assert displayed["destination"] == worker["operational_destination"]
                    (tmp_path / "padc-late-60x.json").write_text(json.dumps(check), encoding="utf-8")
                    page.wait_for_function("!pumping")
            assert live["runtime"].log == reference_runtime.log
            assert live["runtime"].order_completed_at == reference_runtime.order_completed_at
            assert len(reference_runtime.order_completed_at) == len({row["to_number"] for row in rows})
            multi = next(e for e in reference_runtime.log if e["event"] == "TASK_ASSIGNED"
                         and "PLAYBACK-0" in e.get("order_ids", []))
            wid, task = multi["worker_id"], multi["task_id"]
            done = next(e for e in reference_runtime.log if e["event"] == "TASK_COMPLETE" and e["task_id"] == task)
            stages = [e for e in reference_runtime.log if e["event"] == "TRAVEL_BEGIN" and e["worker_id"] == wid
                      and multi["time_min"] <= e["time_min"] < done["time_min"]]
            assert [stage["operational_destination"]["destination_id"] for stage in stages[:2]] == [
                rows[0]["source_bin"], rows[1]["source_bin"]]
            assert len(stages) == 3
            assert stages[-1]["operational_destination"]["destination_type"] in {"DROP_ZONE", "PACKING_STATION"}
            for _ in range(8):
                if page.evaluate("S.getScreenCTM().a >= .7"):
                    break
                page.locator("#zoomIn").click()
            page.evaluate("""id => {
                selectedWorker = id;
                window.destinationMarker = workerEls.get(id).g;
                workerPoseState.delete(id);
            }""", wid)
            for stage in stages:
                label = stage["operational_destination"]["destination_label"]
                page.evaluate("time => {playT = time; renderAt(time)}", stage["time_min"])
                for mode in ("Compact", "Detailed", "Minimal"):
                    page.locator("#resourceLabels").select_option(mode)
                    assert page.evaluate("workerLabelMode") == mode
                    assert page.evaluate("id => selectedWorker === id && workerEls.get(id).g === destinationMarker", wid)
                    assert page.evaluate("id => workerEls.get(id).destination.textContent", wid) == (
                        "" if mode == "Minimal" else label)
                    assert page.evaluate("id => workerEls.get(id).task.textContent", wid) == (
                        f"Job {task}" if mode == "Detailed" else "")
                    pw.expect(page.locator("#inspector")).to_contain_text(label)
            page.evaluate("playT = bufferedUntil; renderAt(playT)")
            page.locator("#resourceLabels").select_option("Compact")
            assert page.evaluate("id => workerEls.get(id).destination.textContent", wid) == "—"
            page.locator("#reset").click()
            pw.expect(page.locator("#simstatus")).to_contain_text("READY", timeout=120000)
            pw.expect(markers).to_have_count(6)
            assert page.evaluate("initialMarkers.every(node=>!node.isConnected)")
            browser.close()


    def run_padc_acceptance_job(scenario, stop_enabled):
        config = deepcopy(scenario)
        origin = "N0614"
        stop_node = "N0613"
        pick_node = "RACK:RF::PA::W::A13::A13::LEFT:B22:B"
        config["picking"].update(start_location=origin, return_to=origin)
        runtime = appmod.ConcurrentWarehouseRuntime(config)
        route, edge_ids, _ = runtime.network.shortest_path(origin, pick_node, "forklift")
        assert route[:2] == [origin, stop_node]
        assert any(row["access_node"] == pick_node for row in config["task_generation"]["bin_catalog"])
        approach = runtime.network.edges[edge_ids[0]]
        traffic = runtime.traffic
        segment_id = traffic.segment_key[approach.id]
        segment = traffic.sr[segment_id]
        ownership = {}
        destinations = {}
        observed_events = {"SEGMENT_WAIT_BEGIN", "TRAFFIC_CONTROL_STOP_BEGIN", "HEADWAY_CLEARANCE_BEGIN"}

        def observe(event, **data):
            runtime.emit(event, **data)
            worker_id = data.get("worker_id")
            if event not in observed_events or event in ownership or data.get("segment_id", segment_id) != segment_id:
                return
            worker = runtime.orchestrator.workers[worker_id]
            job = worker.current_job_id
            assert job and runtime.orchestrator.job_owner[job] == worker_id
            assert not worker.available
            ownership[event] = (job, worker_id)
            destination = next(row for row in runtime.live_snapshot()["workers"] if row["worker_id"] == worker_id)
            destinations[event] = destination["operational_destination"]
            assert destinations[event]["destination_node_id"] == pick_node
            if event in {"TRAFFIC_CONTROL_STOP_BEGIN", "HEADWAY_CLEARANCE_BEGIN"}:
                assert segment.users == 1 and traffic.segment_owner[segment_id] == worker_id

        traffic.emit = observe
        reservation = segment.request()
        traffic.segment_owner[segment_id] = "acceptance-blocker"

        def release_blocker():
            yield runtime.env.timeout(3 / 60)
            traffic.segment_owner.pop(segment_id)
            segment.release(reservation)

        runtime.env.process(release_blocker())
        runtime.prepare([WarehouseOrder("PADC-ACCEPTANCE", 0, [pick_node])])
        runtime.advance_to(30, max_events=10000)
        assert len(runtime.order_completed_at) == 1

        def first(event):
            return next(row for row in runtime.log if row["event"] == event)

        assigned, complete = first("ORCHESTRATOR_JOB_ASSIGNED"), first("ORCHESTRATOR_JOB_COMPLETE")
        arrival = first("EDGE_ENTER")
        assert arrival["edge_id"] == approach.id and arrival["to_node"] == stop_node
        congestion_begin, congestion_end = first("SEGMENT_WAIT_BEGIN"), first("SEGMENT_WAIT")
        headway_begin, headway_end = first("HEADWAY_CLEARANCE_BEGIN"), first("HEADWAY_CLEARANCE_COMPLETE")
        congestion = (congestion_end["time_min"] - congestion_begin["time_min"]) * 60
        headway = (headway_end["time_min"] - headway_begin["time_min"]) * 60
        assert congestion == pytest.approx(3, abs=.001)
        assert traffic.blocked[segment_id] * 60 == pytest.approx(congestion, abs=.001)
        assert headway_begin["minimum_separation_ft"] == pytest.approx(2 * 3.28084)
        assert headway == pytest.approx(headway_begin["clearance_seconds"], abs=.001)
        headway_total = sum(row["clearance_seconds"] for row in runtime.log
                            if row["event"] == "HEADWAY_CLEARANCE_BEGIN")
        assert traffic.policy_wait_minutes["HEADWAY"] * 60 == pytest.approx(headway_total)
        assert set(ownership.values()) == {(assigned["task_id"], assigned["worker_id"])}
        assert complete["task_id"] == assigned["task_id"] and complete["worker_id"] == assigned["worker_id"]
        assert not runtime.orchestrator.job_owner
        approach_mph = approach.distance_ft / arrival["duration_sec"] / 1.46667
        dwell = 0
        stop_count = 0
        if stop_enabled:
            start, finish = first("TRAFFIC_CONTROL_STOP_BEGIN"), first("TRAFFIC_CONTROL_STOP_COMPLETE")
            assert start["control_point_id"] == finish["control_point_id"] == "tcp_p2re6h"
            assert start["job_id"] == finish["job_id"] == assigned["task_id"]
            assert start["time_min"] == pytest.approx(arrival["end_min"], abs=.000001)
            dwell = (finish["time_min"] - start["time_min"]) * 60
            assert dwell == pytest.approx(4, abs=.001)
            begins = [row for row in runtime.log if row["event"] == "TRAFFIC_CONTROL_STOP_BEGIN"]
            ends = [row for row in runtime.log if row["event"] == "TRAFFIC_CONTROL_STOP_COMPLETE"]
            stop_count = len(begins)
            assert stop_count == len(ends)
            for begin, end in zip(begins, ends):
                assert (end["time_min"] - begin["time_min"]) * 60 == pytest.approx(4, abs=.001)
            assert traffic.policy_wait_minutes["STOP::tcp_p2re6h"] * 60 == pytest.approx(stop_count * 4)
            assert approach_mph <= 2 + 1e-9
            assert headway == pytest.approx(2 * 3.28084 / (2 * 1.46667), abs=.001)
            assert finish["time_min"] <= headway_begin["time_min"]
            assert "TRAFFIC_CONTROL_STOP_BEGIN" in ownership
        else:
            assert not traffic.control_point_snapshot()
            assert not any(row["event"].startswith("TRAFFIC_CONTROL_") for row in runtime.log)
        event_names = {"ORCHESTRATOR_JOB_ASSIGNED", "SEGMENT_WAIT_BEGIN", "SEGMENT_WAIT", "EDGE_ENTER",
                       "TRAFFIC_CONTROL_STOP_BEGIN", "TRAFFIC_CONTROL_STOP_COMPLETE",
                       "HEADWAY_CLEARANCE_BEGIN", "HEADWAY_CLEARANCE_COMPLETE", "ORCHESTRATOR_JOB_COMPLETE"}
        events = [row for row in runtime.log if row["event"] in event_names and
                  (row.get("edge_id") == approach.id or row.get("segment_id") == segment_id or
                   row["event"].startswith(("TRAFFIC_CONTROL_", "ORCHESTRATOR_JOB_")))]
        assert all(value == destinations["SEGMENT_WAIT_BEGIN"] for value in destinations.values())
        return {"approach_mph": approach_mph, "stop_seconds": dwell, "destinations_during_wait": destinations,
                "stop_count": stop_count, "congestion_seconds": congestion,
                "headway_seconds": headway, "events": events}


    def test_recovered_padc_policy_on_studio_origin(studio_origin, tmp_path):
        source = Path(os.environ["WDT_RECOVERED_PADC_PROJECT"]).resolve(strict=True)
        fixture = tmp_path / source.name
        shutil.copy2(source, fixture)
        portfolio = json.loads(fixture.read_text(encoding="utf-8-sig"))
        reference = [w for w in portfolio["warehouses"] if w["id"] == "wh_spatial_warehouse"
                     and any(p["id"] == "tcp_p2re6h" and p["rule_type"] == "stop" and p.get("enabled") is not False
                             for p in w["layout"].get("traffic_policy_points", []))]
        assert len(reference) == 1, "Expected the verified PADC warehouse and enabled reference STOP."
        warehouse_id = reference[0]["id"]
        pw = pytest.importorskip("playwright.sync_api")
        chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
        assert chrome
        with pw.sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
            page = browser.new_page()
            # The real Designer can synchronously validate thousands of nodes
            # during Apply, particularly alongside another browser test run.
            page.set_default_timeout(120000)
            page.set_default_navigation_timeout(120000)
            dialogs = []
            def accept(dialog):
                dialogs.append(dialog.message)
                dialog.accept()
            page.on("dialog", accept)
            def apply_reference():
                with page.expect_response("**/api/designer/runtime/apply", timeout=120000) as applied:
                    page.locator("#applySimulationBtn").click(no_wait_after=True)
                assert applied.value.ok, (applied.value.status, dialogs)
            page.goto(studio_origin + "/designer")
            page.locator("#jsonFile").set_input_files(fixture)
            page.wait_for_function("id => !changingProject && project.warehouses.some(w => w.id === id)",
                                   arg=warehouse_id, timeout=120000)
            page.locator("#warehouseSelect").select_option(value=warehouse_id)
            authored_stops = page.evaluate("""() => activeWarehouse().layout.traffic_policy_points
                .filter(point=>point.enabled!==false && point.rule_type==='stop')""")
            assert authored_stops, "The private PADC test copy must contain the reported enabled STOP point."
            expected = {"minimum_separation_m": 2, "junction_stop_seconds": 4, "approach_speed_mph": 2}
            fields = ("tpSeparation", "tpStopSeconds", "tpApproachMph")
            pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server", timeout=120000)
            # The original already contains 2/4/2. Prove a change and restoration across SQLite.
            for field in fields:
                page.locator("#" + field).fill("0")
            page.locator("#saveTrafficPolicyBtn").click()
            pw.expect(page.locator("#trafficPolicyFeedback")).to_contain_text("saved to server", timeout=120000)
            page.reload()
            pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server", timeout=120000)
            for field in fields:
                pw.expect(page.locator("#" + field)).to_have_value("0", timeout=120000)
            for field, value in zip(("tpSeparation", "tpStopSeconds", "tpApproachMph"), expected.values()):
                page.locator("#" + field).fill(str(value))
            page.locator("#saveTrafficPolicyBtn").click()
            pw.expect(page.locator("#trafficPolicyStatus")).to_contain_text("4 s")
            committed = page.evaluate("activeWarehouse().layout.traffic_policies")
            assert all(committed[key] == value for key, value in expected.items())
            pw.expect(page.locator("#trafficPolicyFeedback")).to_contain_text("saved to server", timeout=120000)
            page.reload()
            for field, value in zip(("tpSeparation", "tpStopSeconds", "tpApproachMph"), expected.values()):
                pw.expect(page.locator("#" + field)).to_have_value(str(value), timeout=120000)
            with page.expect_download() as download:
                page.locator("#saveBtn").click()
            exported = tmp_path / "padc-export.warehouse.json"
            download.value.save_as(exported)
            layout = next(w["layout"] for w in json.loads(exported.read_text(encoding="utf-8"))["warehouses"] if w["id"] == warehouse_id)
            for key, value in expected.items():
                assert layout["traffic_policies"][key] == layout["travel_graph"]["traffic_policies"][key] == value
            assert layout["traffic_policy_points"] == reference[0]["layout"]["traffic_policy_points"]
            page.locator("#jsonFile").set_input_files(exported)
            page.wait_for_function("!changingProject && activeWarehouse().layout.travel_graph?.traffic_policies?.junction_stop_seconds === 4", timeout=120000)
            apply_reference()
            confirmed = page.request.get(studio_origin + "/api/designer/runtime/traffic-policy").json()
            assert confirmed["warehouse_id"] == warehouse_id
            assert all(confirmed["policies"][key] == value for key, value in expected.items())
            mapped_ids = {point["id"] for point in confirmed["control_points"]}
            assert all(point["id"] in mapped_ids for point in authored_stops), confirmed["control_point_diagnostics"]
            page.goto(studio_origin + "/simulation")
            pw.expect(page.locator("#trafficPolicyRun")).to_contain_text("4 sec", timeout=120000)
            pw.expect(page.locator("#trafficControlCounts")).to_contain_text("server persisted 1", timeout=120000)
            for point in authored_stops:
                pw.expect(page.get_by_role("button", name="STOP " + (point.get("name") or point["id"]))).to_be_visible()
            stop = next(point for point in confirmed["control_points"] if point["id"] == "tcp_p2re6h")
            assert stop["node_id"] == "N0613"
            assert (stop["compiled_x_ft"], stop["compiled_y_ft"]) == (515, 265)
            assert stop["mapping_error"] is None
            marker = page.locator('[data-traffic-control-id="tcp_p2re6h"]')
            pw.expect(marker).to_have_attribute("transform", "translate(515 265)")
            marker.click()
            for text in ("N0613", "4 s", "2 mph"):
                pw.expect(page.locator("#trafficControlInspector")).to_contain_text(text)
            counts = page.evaluate("trafficControlViewReport().counts")
            for stage in ("authored", "enabled", "server_persisted", "compiled", "mapped", "applied",
                          "runtime_initialized", "browser_received", "rendered", "visible"):
                assert counts[stage] == 1, (stage, counts)
            session = appmod.LIVE_SESSIONS[appmod.ACTIVE_LIVE_SESSION_ID]
            enabled = run_padc_acceptance_job(session["scenario"], stop_enabled=True)
            page.goto(studio_origin + "/designer")
            pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server", timeout=120000)
            page.locator("#trafficPolicy .trafficPointCore").click()
            page.locator("#tcpEnabled").uncheck()
            page.locator("#applyBtn").click()
            pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server", timeout=120000)
            apply_reference()
            page.goto(studio_origin + "/simulation")
            pw.expect(page.locator("#trafficControlCounts")).to_contain_text("runtime initialized 0", timeout=120000)
            pw.expect(marker).to_have_count(0)
            disabled_counts = page.evaluate("trafficControlViewReport().counts")
            assert all(disabled_counts[stage] == 0 for stage in ("enabled", "mapped", "applied",
                       "runtime_initialized", "browser_received", "rendered", "visible"))
            session = appmod.LIVE_SESSIONS[appmod.ACTIVE_LIVE_SESSION_ID]
            disabled = run_padc_acceptance_job(session["scenario"], stop_enabled=False)
            (tmp_path / "padc-acceptance-evidence.json").write_text(json.dumps({
                "enabled_counts": counts, "disabled_counts": disabled_counts,
                "enabled_job": enabled, "disabled_job": disabled,
            }, indent=2), encoding="utf-8")
            browser.close()


def test_save_button_is_in_executable_inline_script():
    from html.parser import HTMLParser
    class Scripts(HTMLParser):
        def __init__(self): super().__init__(); self.active=False; self.inline=[]
        def handle_starttag(self, tag, attrs):
            if tag=='script': self.active='src' not in dict(attrs)
        def handle_endtag(self, tag):
            if tag=='script': self.active=False
        def handle_data(self, data):
            if self.active: self.inline.append(data)
    p=Scripts();p.feed(Path('studio/static/travel_path_designer.html').read_text())
    assert "$('saveTrafficPolicyBtn').onclick=saveTrafficPolicy" in ''.join(p.inline)


def test_migrates_browser_draft_and_reports_revision_conflict(studio_origin):
    pw = pytest.importorskip("playwright.sync_api")
    chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
    assert chrome
    with pw.sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        page = browser.new_page()
        page.goto(studio_origin + "/designer")
        legacy = page.evaluate("""() => {
            const legacy = {...project, id:'legacy-portfolio'};
            activeWarehouse().layout.traffic_policies.junction_stop_seconds=3;
            localStorage.setItem('warehouseSimulationStudioProject',JSON.stringify(legacy));
            return localStorage.getItem('warehouseSimulationStudioProject');
        }""")
        page.locator("#openServerProjectsBtn").click()
        page.locator("#migrateLegacyProjectBtn").click()
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        assert page.evaluate("localStorage.getItem('warehouseSimulationStudioProject')") == legacy
        saved = page.request.get(studio_origin + "/api/designer/project", params={"project_id": "legacy-portfolio"}).json()
        assert saved["project"] == json.loads(legacy)
        competing = {**saved["project"], "name": "Newer server edit"}
        assert page.request.put(studio_origin + "/api/designer/project", data={
            "project": competing, "expected_revision": saved["revision"],
        }).ok
        page.locator("#tpStopSeconds").fill("4")
        page.locator("#saveTrafficPolicyBtn").click()
        pw.expect(page.locator("#dirtyLabel")).to_contain_text("revision conflict")
        pw.expect(page.locator("#trafficPolicyFeedback")).to_contain_text("revision conflict")
        current = page.request.get(studio_origin + "/api/designer/project", params={"project_id": "legacy-portfolio"}).json()
        assert current["project"] == competing
        page.on("dialog", lambda dialog: dialog.accept())
        page.locator("#openServerProjectsBtn").click()
        page.locator("#serverProjectSelect").select_option("legacy-portfolio")
        page.locator("#openServerProjectBtn").click()
        pw.expect(page.locator("#dirtyLabel")).to_have_text("Saved to server")
        pw.expect(page.locator("#tpStopSeconds")).to_have_value("3")
        browser.close()
