"""Capstone 1 (IoT Fleet): Four sandboxed tools that move corrupt rows to quarantine."""

from __future__ import annotations

import json
import math
from pathlib import Path
import chromadb


def list_dir(workdir: Path, directory: str = ".") -> dict:
    try:
        target = (workdir / directory).resolve()
        if workdir.resolve() not in target.parents and target != workdir.resolve():
            return {"ok": False, "error": "PermissionError", "detail": "Path outside workspace."}
        if not target.is_dir():
            return {"ok": False, "error": "FileNotFoundError", "detail": f"Missing directory '{directory}'."}
        return {"ok": True, "entries": sorted(p.name + ("/" if p.is_dir() else "") for p in target.iterdir())}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__, "detail": str(exc)}


def read_telemetry(workdir: Path, filepath: str) -> dict:
    try:
        target = (workdir / filepath).resolve()

        # Prevent access outside the workspace
        if workdir.resolve() not in target.parents:
            return {
                "ok": False,
                "error": "PermissionError",
                "detail": "Path outside workspace."
            }

        if not target.is_file():
            data_dir = workdir / "data"
            hints = sorted(
                f"data/{p.name}" for p in data_dir.iterdir()
            ) if data_dir.is_dir() else []

            return {
                "ok": False,
                "error": "FileNotFoundError",
                "detail": f"Missing '{filepath}'.",
                "hints": hints
            }

        raw = json.loads(target.read_text(encoding="utf-8"))

        if not isinstance(raw, list):
            return {
                "ok": False,
                "error": "SchemaError",
                "detail": "Expected JSON list of telemetry records."
            }

        valid = []
        quarantined = []

        for idx, row in enumerate(raw):

            # Validate node ID
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("node_id"), str)
                or not row["node_id"].strip()
            ):
                quarantined.append({
                    "index": idx,
                    "reason": "malformed_row"
                })
                continue

            # Validate sensor readings
            vals = [
                row.get("bus_v", 0),
                row.get("vds_peak_v", 0),
                row.get("temp_c", 0)
            ]

            if any(
                isinstance(v, bool)
                or not isinstance(v, (int, float))
                or not math.isfinite(float(v))
                for v in vals
            ):
                quarantined.append({
                    "index": idx,
                    "node_id": row["node_id"],
                    "reason": "NaN_or_non_numeric"
                })
                continue

            valid.append(row)

        return {
            "ok": True,
            "filepath": filepath,
            "records": valid,
            "quarantined": quarantined
        }

    except Exception as exc:
        return {
            "ok": False,
            "error": type(exc).__name__,
            "detail": str(exc)
        }


def query_specs(workdir: Path, query_text: str) -> dict:
    try:
        client = chromadb.PersistentClient(path=str(workdir / "capstone_memory"))
        col = client.get_or_create_collection("iot_specs")
        if col.count() == 0:
            return {"ok": True, "hits": []}
        res = col.query(query_texts=[query_text], n_results=min(2, col.count()), include=["documents", "distances"])
        return {"ok": True, "hits": [{"text": d, "distance": round(float(dist), 4)} for d, dist in zip(res["documents"][0], res["distances"][0])]}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__, "detail": str(exc)}


def write_report(workdir: Path, filepath: str, content: str) -> dict:
    try:
        target = (workdir / filepath).resolve()
        if workdir.resolve() not in target.parents and target != workdir.resolve():
            return {"ok": False, "error": "PermissionError", "detail": "Path escapes workspace."}
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {"ok": True, "filepath": filepath, "bytes_written": len(content.encode("utf-8"))}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__, "detail": str(exc)}

def compute_mosfet_power_loss(
    workdir: Path,
    id_a: float,
    rds_ohm: float,
    ta_c: float,
    r_theta_ja: float
) -> dict:
    """Estimate MOSFET power loss and junction temperature."""
    try:
        values = [id_a, rds_ohm, ta_c, r_theta_ja]

        if any(
            isinstance(v, bool)
            or not isinstance(v, (int, float))
            or not math.isfinite(float(v))
            for v in values
        ):
            return {
                "ok": False,
                "error": "InvalidInput",
                "detail": "All inputs must be finite numbers."
            }

        if id_a < 0 or rds_ohm < 0 or r_theta_ja < 0:
            return {
                "ok": False,
                "error": "InvalidInput",
                "detail": "Current, resistance and thermal resistance cannot be negative."
            }

        power_loss = (id_a ** 2) * rds_ohm
        junction_temp = ta_c + (power_loss * r_theta_ja)

        return {
            "ok": True,
            "power_loss_w": round(power_loss, 4),
            "junction_temp_c": round(junction_temp, 2)
        }

    except Exception as exc:
        return {
            "ok": False,
            "error": type(exc).__name__,
            "detail": str(exc)
        }
def rank_maintenance_priority(workdir: Path, records: list) -> dict:
    """Assign maintenance priority based on motor telemetry."""
    try:
        if not isinstance(records, list):
            return {
                "ok": False,
                "error": "InvalidInput",
                "detail": "Records must be a list."
            }

        results = []

        for row in records:
            if not isinstance(row, dict) or not isinstance(row.get("node_id"), str) or not row["node_id"].strip():
                continue

            values = [row.get("bus_v"), row.get("vds_peak_v"), row.get("temp_c")]

            if any(
                isinstance(v, bool)
                or not isinstance(v, (int, float))
                or not math.isfinite(float(v))
                for v in values
            ):
                continue

            bus_v, vds, temp = values

            score = 0
            reasons = []

            if vds > 100:
                score += 3
                reasons.append("MOSFET voltage limit exceeded")
            elif vds > 85:
                score += 1
                reasons.append("Inductive ringing warning")

            if temp > 85:
                score += 3
                reasons.append("Temperature limit exceeded")

            if bus_v < 18:
                score += 3
                reasons.append("Supply voltage below minimum")

            if score >= 3:
                priority = "CRITICAL"
            elif score >= 1:
                priority = "WARNING"
            else:
                priority = "NOMINAL"

            results.append({
                "node_id": row["node_id"],
                "priority": priority,
                "score": score,
                "reasons": reasons
            })

        results.sort(
            key=lambda item: item["score"],
            reverse=True
        )

        return {"ok": True, "rankings": results}

    except Exception as exc:
        return {
            "ok": False,
            "error": type(exc).__name__,
            "detail": str(exc)
        }        
TOOL_REGISTRY = {
    "list_dir": list_dir,
    "read_telemetry": read_telemetry,
    "query_specs": query_specs,
    "write_report": write_report,
    "compute_mosfet_power_loss": compute_mosfet_power_loss,
    "rank_maintenance_priority": rank_maintenance_priority,
}
