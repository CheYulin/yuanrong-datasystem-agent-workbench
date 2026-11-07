"""Raw suites use actual SDK roots and keep legacy archive guards strict."""
import copy
import io
import json
import tarfile

import pytest

from trace_test_loader import load_fresh
from trace_analysis.collection_bands import RAW_BANDS, raw_band_index


def root(status, duration, *, operation="DS_KV_CLIENT_GET"):
    return {"text": f"2026-11-06T10:00:00 | I | access | | 7:8 | trace | | {status} | {operation} | {duration} | 4096 | {{}} | ",
            "source": "raw.tar.gz", "member": "client/access.log", "line": 7}


@pytest.mark.parametrize("duration,label", [(0, "<5ms"), (4999, "<5ms"), (5000, "5–7ms"),
    (6999, "5–7ms"), (7000, "7–10ms"), (9999, "7–10ms"), (10000, "10–20ms"),
    (20000, "10–20ms"), (20001, ">20ms")])
def test_actual_root_boundaries_ignore_model_latency_and_worker_retry(duration, label):
    summary = {"traces": {"t": {"evidence": [root(0, duration), root(1001, 20001, operation="DS_POSIX_GET")],
                                  "errors": {"status=1001": 1}}}}
    mapping, counts, provenance = raw_band_index(summary, [{"trace_id": "t", "client_ms": float("nan"), "failed": True}])
    assert mapping == {"t": label}
    assert counts == {label: 1}
    assert provenance["observations"]["t"]["status"] == 0
    assert provenance["observations"]["t"]["duration_us"] == duration


def test_errors_missing_ambiguous_and_duplicate_evidence_preserve_every_trace():
    summary = {"traces": {
        "error": {"evidence": [root(1001, 20)]},
        "missing": {"evidence": [root(0, 20, operation="DS_POSIX_GET")]},
        "ambiguous": {"evidence": [root(0, 20), root(0, 21)]},
        "duplicate": {"evidence": [root(0, 20), root(0, 20)]}}}
    rows = [{"trace_id": key} for key in summary["traces"]]
    mapping, counts, provenance = raw_band_index(summary, rows)
    assert counts == {RAW_BANDS[-2]: 1, RAW_BANDS[-1]: 2, "<5ms": 1}
    assert set(mapping) == set(summary["traces"])
    assert sum(counts.values()) == len(rows)
    assert provenance["observations"]["ambiguous"]["reason"] == "ambiguous_root_access"
    assert provenance["observations"]["missing"]["duration_us"] is None
    with pytest.raises(ValueError, match="unmatched Trace IDs"):
        raw_band_index(summary, [{"trace_id": "foreign"}])
    with pytest.raises(ValueError, match="duplicate Trace IDs"):
        raw_band_index(summary, [rows[0], rows[0]])


def test_distinct_same_duration_roots_are_ambiguous_not_deduplicated():
    first = root(0, 20)
    second = {**first, "text": first["text"].replace("7:8", "7:9")}
    mapping, _, provenance = raw_band_index({"traces": {"t": {"evidence": [first, second]}}},
                                           [{"trace_id": "t"}])
    assert mapping["t"] == RAW_BANDS[-1]
    assert provenance["observations"]["t"]["duration_us"] is None


def raw_case(tmp_path):
    archive = tmp_path / "raw.tar.gz"
    with tarfile.open(archive, "w:gz") as stream:
        payload = b"ordinary raw log file, not classified Trace filenames"
        info = tarfile.TarInfo("client/access.log"); info.size = len(payload)
        stream.addfile(info, io.BytesIO(payload))
    summary = tmp_path / "summary.json"
    summary.write_text(json.dumps({"traces": {"fast": {"evidence": [root(0, 10)]},
                                             "error": {"evidence": [root(1001, 50)]}}}))
    analysis = tmp_path / "read.json"
    analysis.write_text(json.dumps({"traces": [{"trace_id": "fast", "client_ms": .01, "failed": False},
                                               {"trace_id": "error", "client_ms": .05, "failed": True}]}))
    return {"id": "raw", "input_layout": "raw_logs", "input_archive": str(archive),
            "triage_json": str(summary), "analysis_json": str(analysis)}


def test_explicit_raw_mode_is_full_population_not_fallback_for_legacy(tmp_path):
    cfg = raw_case(tmp_path)
    suite = load_fresh("suite")
    result = suite.build_suite({"schema_version": 1, "runs": [cfg], "sampling": {"max_per_band": 1}})
    run = result["runs"][0]
    assert run["trace_count"] == 2
    assert run["bands"]["<5ms"]["sample_count"] == 1
    assert run["bands"][RAW_BANDS[-2]]["sample_count"] == 1
    assert not any(band["capped"] for band in run["bands"].values())
    assert run["overview_summary"]["read"]["bands"] == {"<5ms": 1, RAW_BANDS[-2]: 1}
    page = suite.render_suite_html(result, "")
    assert 'const BAND_ORDER=["<5ms"' in page
    assert "本报告使用 capped anomaly samples" not in page
    assert "未观测（SDK根操作）" in page
    cfg.pop("input_layout")
    with pytest.raises(ValueError, match="unmatched Trace IDs"):
        suite.build_suite({"schema_version": 1, "runs": [cfg]})


def test_raw_layout_propagates_and_rejects_unknown_modes(tmp_path):
    cfg = raw_case(tmp_path)
    cfg["input_layout"] = "guess_when_unmatched"
    with pytest.raises(ValueError, match="input_layout"):
        load_fresh("suite").build_suite({"schema_version": 1, "runs": [cfg]})


def test_unknown_root_does_not_display_model_fallback_zero_latency(tmp_path):
    cfg = raw_case(tmp_path)
    __import__("pathlib").Path(cfg["triage_json"]).write_text(json.dumps({"traces": {"t": {"evidence": []}}}))
    __import__("pathlib").Path(cfg["analysis_json"]).write_text(json.dumps({"traces": [{"trace_id": "t", "client_ms": 0}]}))
    result = load_fresh("suite").build_suite({"schema_version": 1, "runs": [cfg]})["runs"][0]
    assert result["bands"][RAW_BANDS[-1]]["client_p50_ms"] is None
    assert result["bands"][RAW_BANDS[-1]]["client_p90_ms"] is None
    assert result["overview_summary"]["read"]["p50_ms"] is None
    assert result["overview_summary"]["read"]["p90_ms"] is None


def test_independent_delivery_rejects_tampered_band_provenance(tmp_path):
    cfg = raw_case(tmp_path)
    suite = load_fresh("suite").build_suite({"schema_version": 1, "runs": [cfg]})
    from trace_analysis import delivery_validation
    # Other intentionally minimal fixture models may report missing artifacts;
    # the raw provenance check must specifically reject each tampering variant.
    for fault in ("counts", "root_status", "overview_bands", "overview_latency", "layout"):
        run = copy.deepcopy(suite["runs"][0])
        if fault == "counts":
            run["bands"]["<5ms"]["sample_count"] = 2
        elif fault == "root_status":
            run["band_provenance"]["observations"]["fast"]["status"] = 1001
        elif fault == "overview_bands":
            run["overview_summary"]["read"]["bands"] = {"<5ms": 2}
        elif fault == "overview_latency":
            run["overview_summary"]["read"]["p90_ms"] = 0
        else:
            run.pop("input_layout")
        errors = []
        delivery_validation._model_checks(tmp_path, cfg, run, errors)
        assert any(any(term in error for term in (".bands:", ".band_provenance:", ".overview.", ".input_layout:"))
                   for error in errors)


def test_full_raw_pipeline_publishes_and_validates_source_population(tmp_path):
    from test_ds_trace_stage_resume import make_case
    from trace_analysis import pipeline, delivery_validation
    manifest, output = make_case(tmp_path)
    config = json.loads(manifest.read_text())
    archive = config["runs"][0]["input_archive"]
    with tarfile.open(archive) as stream:
        payload = stream.extractfile(stream.getmembers()[0]).read()
    with tarfile.open(archive, "w:gz") as stream:
        info = tarfile.TarInfo("client/ds_client.INFO.log"); info.size = len(payload)
        stream.addfile(info, io.BytesIO(payload))
    config["runs"][0]["input_layout"] = "raw_logs"
    manifest.write_text(json.dumps(config))
    result = pipeline.run_pipeline(manifest, output, False, jobs=1)
    assert result["validation"]["valid"]
    assert result["runs"][0]["input_layout"] == "raw_logs"
    assert delivery_validation.validate_pipeline_bundle(output)["valid"]
    validation = json.loads((output / "pipeline.validation.json").read_text())
    suite = json.loads(__import__("pathlib").Path(validation["suite"]["analysis"]).read_text())
    run = suite["runs"][0]
    assert sum(band["sample_count"] for band in run["bands"].values()) == run["read_summary"]["trace_count"]
    assert set(run["band_provenance"]["observations"]) == set(
        row["trace_id"] for row in json.loads((output / result["runs"][0]["analysis_json"]).read_text())["traces"])
