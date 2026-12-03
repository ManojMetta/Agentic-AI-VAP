"""Capstone 1 (IoT Fleet): Test missing file recovery, quarantine, and memory speedup."""

from __future__ import annotations

import pytest
import json
import shutil
from pathlib import Path
from capstone_1_iot.agent import run_agent
from capstone_1_iot.tools import (
    list_dir,
    read_telemetry,
    write_report,
    compute_mosfet_power_loss,
    rank_maintenance_priority,
)


def test_iot_tools_handle_missing_and_corrupt(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "bad.json").write_text('[{"node_id": "N1", "bus_v": "NaN", "vds_peak_v": 50, "temp_c": 40}]', encoding="utf-8")
    miss = read_telemetry(tmp_path, "nope.json")
    assert miss["ok"] is False and miss["hints"] == ["data/bad.json"]

    res = read_telemetry(tmp_path, "data/bad.json")
    assert res["ok"] is True and len(res["quarantined"]) == 1 and len(res["records"]) == 0
    assert list_dir(tmp_path, "data")["ok"] is True


def test_iot_agent_self_heal_and_recall(tmp_path: Path):
    shutil.copytree(Path(__file__).resolve().parent / "data", tmp_path / "data")
    goal = "Diagnose IoT fleet overvoltage and thermal anomalies."
    r1 = run_agent(goal, workdir=tmp_path, mock_llm=True)
    trace1 = [json.loads(line) for line in (tmp_path / "trace.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any(row["status"] == "error" for row in trace1)
    assert any(row["status"] == "recovered" for row in trace1)
    assert (tmp_path / "out" / "iot_report.md").exists()

    r2 = run_agent(goal, workdir=tmp_path, mock_llm=True)
    assert r2["recalled"] >= 1
    assert r2["steps"] < r1["steps"]

    def test_read_telemetry_rejects_invalid_values(tmp_path: Path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()

        bad_data = [
            {"node_id": "N1", "bus_v": "NaN", "vds_peak_v": 50, "temp_c": 40},
            {"node_id": "N2", "bus_v": 24, "vds_peak_v": float("inf"), "temp_c": 40},
            {"node_id": "", "bus_v": 24, "vds_peak_v": 50, "temp_c": 40},
            {"bus_v": 24, "vds_peak_v": 50, "temp_c": 40},
        ]

        file = data_dir / "invalid.json"
        file.write_text(json.dumps(bad_data), encoding="utf-8")

        result = read_telemetry(tmp_path, "data/invalid.json")

        assert result["ok"] is True
        assert len(result["records"]) == 0
        assert len(result["quarantined"]) == 4


def test_read_telemetry_rejects_wrong_json_root(tmp_path: Path):
    file = tmp_path / "wrong.json"
    file.write_text('{"node_id": "N1"}', encoding="utf-8")

    result = read_telemetry(tmp_path, "wrong.json")

    assert result["ok"] is False
    assert result["error"] == "SchemaError"


def test_path_escape_is_rejected(tmp_path: Path):
    assert list_dir(tmp_path, "../../")["ok"] is False

    with pytest.raises(PermissionError):
        read_telemetry(tmp_path, "../../.env")

    assert write_report(
        tmp_path, "../../outside.md", "test"
    )["ok"] is False


def test_custom_tools():
    power = compute_mosfet_power_loss(None, 2, 0.1, 30, 20)

    assert power["ok"] is True
    assert power["power_loss_w"] == 0.4
    assert power["junction_temp_c"] == 38.0

    invalid_power = compute_mosfet_power_loss(None, -2, 0.1, 30, 20)
    assert invalid_power["ok"] is False

    records = [
        {"node_id": "N1", "bus_v": 24, "vds_peak_v": 108, "temp_c": 94},
        {"node_id": "N2", "bus_v": 24, "vds_peak_v": 60, "temp_c": 45},
    ]

    ranking = rank_maintenance_priority(None, records)

    assert ranking["ok"] is True
    assert ranking["rankings"][0]["priority"] == "CRITICAL"
    assert ranking["rankings"][1]["priority"] == "NOMINAL"

def test_read_telemetry_rejects_invalid_values(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    bad_data = [
        {"node_id": "N1", "bus_v": "NaN", "vds_peak_v": 50, "temp_c": 40},
        {"node_id": "N2", "bus_v": 24, "vds_peak_v": float("inf"), "temp_c": 40},
        {"node_id": "", "bus_v": 24, "vds_peak_v": 50, "temp_c": 40},
        {"bus_v": 24, "vds_peak_v": 50, "temp_c": 40},
    ]

    (data_dir / "invalid.json").write_text(
        json.dumps(bad_data), encoding="utf-8"
    )

    result = read_telemetry(tmp_path, "data/invalid.json")

    assert result["ok"] is True
    assert len(result["records"]) == 0
    assert len(result["quarantined"]) == 4
