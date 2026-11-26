from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import csv


DEFAULT_PICK_STORAGE_TYPES = ("200", "210", "400", "410", "500", "510", "520", "915")
DEFAULT_MOVEMENT_TYPES = ("601",)


def truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def business_location_id(node) -> str:
    """Return an unambiguous WMS-friendly location identity for a physical node.

    For SAP WM bins the preferred identity is storage_type/storage_bin, e.g.
    400/W074505.  This avoids collisions when the same storage-bin text exists
    in more than one storage type while remaining readable in scenarios/UI.
    """
    meta = node.metadata or {}
    storage_type = str(
        meta.get("storage_type", "")
        or meta.get("VLTYP", "")
        or meta.get("LGTYP", "")
    ).strip()
    storage_bin = str(
        meta.get("storage_bin", "")
        or meta.get("VLPLA", "")
        or meta.get("LGPLA", "")
        or meta.get("bin", "")
        or str(node.id).split("::")[-1]
    ).strip()
    if storage_type and storage_bin:
        return f"{storage_type}/{storage_bin}"
    return storage_bin or str(node.id)


def graph_pick_catalog(net, storage_types=DEFAULT_PICK_STORAGE_TYPES):
    allowed = {str(x).strip() for x in storage_types if str(x).strip()}
    rows = []
    counts = Counter()
    for node in net.nodes.values():
        if node.kind != "bin" and not str(node.id).upper().startswith("BIN::"):
            continue
        meta = node.metadata or {}
        st = str(
            meta.get("storage_type", "")
            or meta.get("VLTYP", "")
            or meta.get("LGTYP", "")
        ).strip()
        if allowed and st and st not in allowed:
            continue
        if truthy(meta.get("is_blocked", False)):
            continue
        identity = business_location_id(node)
        if not identity:
            continue
        zone = str(node.zone or meta.get("zone", "") or identity.split("/")[-1][:1]).strip()
        rows.append({
            "storage_type": st,
            "zone": zone,
            "location": identity,
            "node_id": str(node.id),
        })
        counts[st or "unknown"] += 1
    return rows, dict(sorted(counts.items()))


def balanced_graph_sample(rows, limit=24):
    groups = defaultdict(list)
    for row in sorted(rows, key=lambda x: (x["storage_type"], x["zone"], x["location"])):
        groups[(row["storage_type"], row["zone"])].append(row)

    out = []
    seen = set()
    keys = sorted(groups)
    idx = 0
    limit = max(1, min(int(limit or 24), 200))
    while len(out) < limit and keys:
        progressed = False
        for key in keys:
            bucket = groups[key]
            if idx < len(bucket):
                location = bucket[idx]["location"]
                if location not in seen:
                    out.append(location)
                    seen.add(location)
                progressed = True
                if len(out) >= limit:
                    break
        if not progressed:
            break
        idx += 1
    return out


def infer_history_root(graph_path: str | Path | None) -> Path | None:
    if not graph_path:
        return None
    p = Path(graph_path)
    if p.name.lower() == "reference":
        return None
    parent = p.parent
    if parent.name.lower() == "graph":
        return parent.parent
    return parent


def _find_file(root: Path, names: tuple[str, ...]) -> Path | None:
    # Common locations first; avoid recursive scanning unless necessary.
    common_dirs = [root, root / "raw", root / "processed", root / "results"]
    for d in common_dirs:
        for name in names:
            p = d / name
            if p.exists() and p.is_file():
                return p

    wanted = {x.lower() for x in names}
    try:
        for p in root.rglob("*.csv"):
            if p.name.lower() in wanted:
                return p
    except OSError:
        pass
    return None


def _read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        yield from csv.DictReader(fh)


def historical_outbound_pick_catalog(
    net,
    root: str | Path,
    storage_types=DEFAULT_PICK_STORAGE_TYPES,
    movement_types=DEFAULT_MOVEMENT_TYPES,
):
    """Return graph-valid SAP pick locations observed in historical outbound work.

    Priority:
      1. LTAP_OUTBOUND_PICK.csv (already filtered by earlier replay pipeline)
      2. LTAP_ENRICHED.csv (filter BWLVS if available)
      3. LTAP.csv joined to LTAK.csv on LGNUM/TANUM for BWLVS

    The returned location identity is storage_type/storage_bin, never bare bin.
    """
    root = Path(root)
    if not root.exists():
        return [], {
            "available": False,
            "reason": f"Historical data root not found: {root}",
            "root": str(root),
        }

    allowed_st = {str(x).strip() for x in storage_types if str(x).strip()}
    allowed_mv = {str(x).strip() for x in movement_types if str(x).strip()}

    ltap = _find_file(root, ("LTAP_OUTBOUND_PICK.csv", "LTAP_ENRICHED.csv", "LTAP.csv"))
    if not ltap:
        return [], {
            "available": False,
            "reason": "No LTAP_OUTBOUND_PICK.csv, LTAP_ENRICHED.csv, or LTAP.csv found",
            "root": str(root),
        }

    source_kind = ltap.name
    bwlvs_by_to = {}
    joined_header = None

    # Raw LTAP normally needs LTAK to identify outbound movement type 601.
    if ltap.name.upper() == "LTAP.CSV":
        ltak = _find_file(root, ("LTAK.csv",))
        if ltak:
            for row in _read_csv(ltak):
                key = (str(row.get("LGNUM", "")).strip(), str(row.get("TANUM", "")).strip())
                if key[1]:
                    bwlvs_by_to[key] = str(row.get("BWLVS", "")).strip()
        else:
            return [], {
                "available": False,
                "reason": "Raw LTAP.csv found but LTAK.csv is missing; cannot identify outbound movement 601 safely",
                "root": str(root),
                "ltap": str(ltap),
            }

    counts = Counter()
    matched_rows = 0
    considered_rows = 0
    rejected_not_graph = 0
    rejected_ambiguous = 0
    rejected_movement = 0
    rejected_storage_type = 0

    for row in _read_csv(ltap):
        if joined_header is None:
            joined_header = {str(k).upper() for k in row.keys()}
        considered_rows += 1

        st = str(row.get("VLTYP", row.get("LGTYP", ""))).strip()
        bin_id = str(row.get("VLPLA", row.get("LGPLA", ""))).strip()
        if not st or not bin_id:
            continue
        if allowed_st and st not in allowed_st:
            rejected_storage_type += 1
            continue

        movement = str(row.get("BWLVS", "")).strip()
        if not movement and bwlvs_by_to:
            key = (str(row.get("LGNUM", "")).strip(), str(row.get("TANUM", "")).strip())
            movement = bwlvs_by_to.get(key, "")

        # LTAP_OUTBOUND_PICK is already outbound-filtered; otherwise require movement match.
        if ltap.name.upper() != "LTAP_OUTBOUND_PICK.CSV" and allowed_mv and movement not in allowed_mv:
            rejected_movement += 1
            continue

        location = f"{st}/{bin_id}"
        try:
            net.resolve_location(location, strict=True)
        except KeyError:
            rejected_not_graph += 1
            continue
        except ValueError:
            rejected_ambiguous += 1
            continue

        counts[location] += 1
        matched_rows += 1

    ranked = [
        {"location": loc, "pick_count": count}
        for loc, count in sorted(counts.items(), key=lambda x: (-x[1], x[0]))
    ]
    return ranked, {
        "available": True,
        "root": str(root),
        "source_file": str(ltap),
        "source_kind": source_kind,
        "considered_rows": considered_rows,
        "matched_rows": matched_rows,
        "unique_locations": len(ranked),
        "rejected_not_graph": rejected_not_graph,
        "rejected_ambiguous": rejected_ambiguous,
        "rejected_movement": rejected_movement,
        "rejected_storage_type": rejected_storage_type,
        "movement_types": sorted(allowed_mv),
    }
