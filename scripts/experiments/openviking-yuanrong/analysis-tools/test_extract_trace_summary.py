import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("extract", Path(__file__).with_name("extract_trace_summary.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class ObservationTests(unittest.TestCase):
    def test_partial_stage_mode_is_explicit_and_hash_guarded(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run_root = root / "runs/r"
            run_root.mkdir(parents=True)
            config, checks, hashes = {"id": "r"}, {}, {}
            for stage, field in m.STAGE_FIELDS.items():
                p = run_root / (stage + ".json")
                p.write_text('{"traces":{}}')
                config[field] = str(p.relative_to(root))
                checks[stage] = {"valid": True}
                hashes[config[field]] = m.sha256(p)
            (run_root / "pipeline.checkpoint.json").write_text(json.dumps({"result": {"run": config, "validation": checks}, "artifacts": hashes}))
            (root / "pipeline.validation.json").write_text(json.dumps({"valid": False, "runs": {"r": checks}, "suite": {"valid": False, "errors": ["run r has 2 unmatched Trace IDs"]}}))
            runs, metadata = m.validated_stage_runs(root)
            self.assertEqual(len(runs), 1)
            self.assertFalse(metadata["pipeline_valid"])
            self.assertEqual(metadata["suite_status"], "failed_raw_archive_filename_contract")
            (root / config["triage_json"]).write_text("changed")
            with self.assertRaises(ValueError):
                m.validated_stage_runs(root)

    def test_missing_is_not_zero_and_event_counts_differ_from_traces(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "summary.json"
            path.write_text(json.dumps({"traces": {
                "a": {"flows": {"DS_KV_CLIENT_GET": 2}, "access_latency_ms_by_role": {"client": {"count": 2, "max": 1.5}},
                      "latency_summary_us": {"client.rpc.get": 0, "client.process.get": 0, "tick_dropped": 2},
                      "rpc_calls": [{"method": "Get", "fields_us": {"server_req_queue_us": 2, "cntl_deadline_us": 123456789}}, {"method": "Get", "fields_us": {"server_req_queue_us": 4}}]},
                "b": {"flows": {"DS_KV_CLIENT_GET": 1}, "latency_summary_us": {"client.rpc.get": 10}},
                "c": {"flows": {"DS_KV_CLIENT_GET": 1}},
                "ambiguous": {"flows": {"DS_KV_CLIENT_GET": 1, "DS_KV_CLIENT_SET": 1}, "latency_summary_us": {"x": 999}},
            }}))
            result = m.normalize([("r1", path)], sealed=False)
            rows = {r["phase"]: r for r in result["rows"]}
            self.assertNotIn("latencySummary.x", rows)
            self.assertNotIn("latencySummary.tick_dropped", rows)
            self.assertNotIn("rpc.Get.cntl_deadline_us", rows)
            self.assertEqual(rows["latencySummary.client.process.get"]["coverage"]["value_kind"], "upstream_derived_parent_budget")
            self.assertEqual(rows["latencySummary.client.rpc.get"]["samples"], 2)
            self.assertEqual(rows["latencySummary.client.rpc.get"]["p50_us"], 5)
            self.assertEqual(rows["latencySummary.client.rpc.get"]["coverage"]["eligible_single_operation_traces"], 3)
            self.assertEqual(rows["client_access.trace_max"]["p50_us"], 1500)
            self.assertEqual(rows["rpc.Get.server_req_queue_us"]["samples"], 2)
            self.assertEqual(rows["rpc.Get.server_req_queue_us"]["coverage"]["observed_traces"], 1)
            self.assertAlmostEqual(rows["rpc.Get.server_req_queue_us"]["p99_us"], 3.98)

    def test_selects_validated_publication_instead_of_stale_root_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            publication = root / "publications" / "new"
            publication.mkdir(parents=True)
            (publication / "suite.analysis.json").write_text("{}")
            (publication / "summary.json").write_text('{"traces":{}}')
            (publication / "suite.manifest.json").write_text(json.dumps({"schema_version": 1, "runs": [{"id": "actual", "triage_json": "summary.json"}]}))
            (publication / "publication.validation.json").write_text('{"valid":true}')
            (root / "suite.manifest.json").write_text('{"runs":[{"id":"stale"}]}')
            (root / "pipeline.validation.json").write_text(json.dumps({"valid": True, "suite": {"valid": True, "analysis": str(publication / "suite.analysis.json")}}))
            self.assertEqual(m.sealed_runs(root), [("actual", publication / "summary.json")])
            (publication / "publication.validation.json").write_text('{"valid":false}')
            with self.assertRaises(ValueError):
                m.sealed_runs(root)

    def test_negative_is_rejected_and_empty_remains_absent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "summary.json"
            path.write_text(json.dumps({"traces": {"a": {"flows": {"DS_KV_CLIENT_SET": 1}, "latency_summary_us": {"x": -1}}}}))
            result = m.normalize([("r", path)], sealed=True)
            self.assertEqual(result["rows"], [])
            self.assertTrue(any("negative" in s for s in result["limitations"]))


if __name__ == "__main__":
    unittest.main()
