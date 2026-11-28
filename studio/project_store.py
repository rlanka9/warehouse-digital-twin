"""Transactional storage for native Designer projects."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from warehouse_des.control_points import control_configuration_id
from warehouse_des.physical.occupancy import following_configuration_id


class ProjectSave(BaseModel):
    project: dict
    expected_revision: int = Field(ge=0, strict=True)


def project_router(data_root):
    router = APIRouter(prefix="/api/designer")

    @contextmanager
    def database():
        try:
            root: Path = data_root()
            root.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(root / "warehouse_projects.sqlite3", timeout=10)
            try:
                connection.row_factory = sqlite3.Row
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS projects (
                        id TEXT PRIMARY KEY, name TEXT NOT NULL, revision INTEGER NOT NULL,
                        modified_at TEXT NOT NULL, size_bytes INTEGER NOT NULL, payload BLOB NOT NULL
                    )
                """)
                with connection:
                    yield connection
            finally:
                connection.close()
        except (OSError, sqlite3.Error) as exc:
            raise HTTPException(503, "Project storage is unavailable. Check the application data directory and disk space.") from exc

    columns = "id, name, revision, modified_at, size_bytes"

    @router.get("/projects")
    def list_projects():
        with database() as db:
            rows = db.execute(f"SELECT {columns} FROM projects ORDER BY modified_at DESC, id")
            return {"projects": [dict(row) for row in rows]}

    @router.get("/project")
    def load_project(project_id: str = Query(min_length=1), policy_only: bool = False, following_only: bool = False):
        with database() as db:
            row = db.execute(f"SELECT {columns}, payload FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Warehouse project was not found.")
        result = dict(row)
        project = json.loads(result.pop("payload"))
        if following_only:
            result["warehouses"] = {warehouse["id"]: following_configuration_id(
                warehouse["layout"], warehouse.get("supply") or {}) for warehouse in project["warehouses"]}
            return result
        result["policies"] = [
                {
                    "id": warehouse["id"],
                    "policy": {
                        field: (warehouse["layout"].get("traffic_policies") or {}).get(field)
                        for field in ("minimum_separation_m", "junction_stop_seconds", "approach_speed_mph", "right_of_way")
                    },
                    "control_point_count": sum(
                        point.get("enabled") is not False
                        for point in (warehouse["layout"].get("traffic_policy_points") or [])
                        if isinstance(point, dict)
                    ),
                    "authored_control_point_count": len(warehouse["layout"].get("traffic_policy_points") or []),
                    "configuration_id": control_configuration_id(warehouse["layout"]),
                }
                for warehouse in project["warehouses"]
        ]
        if not policy_only:
            result["project"] = project
        return result

    @router.put("/project")
    def save_project(request: ProjectSave):
        project = request.project
        project_id = project.get("id")
        if project_id is None:
            project_id = project.get("project_id")
        warehouses = project.get("warehouses")
        if (project.get("schema") != "warehouse-simulation-project-v1"
            or not isinstance(project_id, str) or not project_id.strip()
            or not isinstance(warehouses, list) or not warehouses
            or any(not isinstance(w, dict) or not isinstance(w.get("id"), str)
                   or not w["id"].strip() or not isinstance(w.get("layout"), dict) for w in warehouses)):
            raise HTTPException(422, "Expected a native warehouse project with a project ID and at least one identified warehouse layout.")
        warehouse_ids = {w["id"] for w in warehouses}
        if len(warehouse_ids) != len(warehouses) or project.get("active_warehouse_id") not in warehouse_ids:
            raise HTTPException(422, "Warehouse IDs must be unique and the active warehouse must belong to the project.")
        try:
            payload = json.dumps(project, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise HTTPException(422, "Warehouse project could not be serialized.") from exc
        name = project.get("name")
        name = name if isinstance(name, str) else "Warehouse Project"
        revision = request.expected_revision + 1
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT revision FROM projects WHERE id = ?", (project_id,)).fetchone()
            actual = current["revision"] if current else 0
            if actual != request.expected_revision:
                raise HTTPException(409, {"message": "Project revision conflict. Open the latest server project or export your local edits.", "current_revision": actual})
            modified_at = datetime.now(timezone.utc).isoformat()
            db.execute("""
                INSERT INTO projects (id, name, revision, modified_at, size_bytes, payload)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, revision=excluded.revision,
                    modified_at=excluded.modified_at, size_bytes=excluded.size_bytes, payload=excluded.payload
            """, (project_id, name, revision, modified_at, len(payload), payload))
        return {"id": project_id, "name": name, "revision": revision, "modified_at": modified_at, "size_bytes": len(payload)}

    return router
