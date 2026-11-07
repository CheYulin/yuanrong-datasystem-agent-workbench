#!/usr/bin/env python3
"""Run verified analysis-only tests and a separate, complete raw-log pipeline."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

PATCH = "4bbb81194fba10b36a00007e710f8fe6e1efbb88e2b8873478a195e97595a75c"
BASE = "5693607ffadabd4a450e3bceca93ee7373d8defd"


def save(path, data):
    temporary = path.with_suffix(path.suffix + ".incoming")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--job-dir", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    root, job = args.task_root.resolve(), args.job_dir.resolve()
    source = root / "analysis-patched/datasystem"
    job.mkdir(parents=True, exist_ok=True)
    if (job / "analysis-job.receipt.json").exists() and not args.resume:
        raise ValueError("Existing receipt requires an explicit terminal-job audit and --resume")
    patch = subprocess.check_output(["git", "-C", str(source), "diff", "--binary", "HEAD"])
    assert hashlib.sha256(patch).hexdigest() == PATCH
    assert subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip() == BASE
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    receipt = {"status": "running", "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
               "base": BASE, "analysis_patch_sha256": PATCH,
               "runtime_source": str(root / "datasystem"), "analyzer_source": str(source), "steps": []}
    try:
        tests = ["tests/scripts/ds_trace_analysis/analysis/test_ds_trace_raw_suite.py",
                 "tests/scripts/ds_trace_analysis/analysis/test_ds_trace_bottleneck_suite.py",
                 "tests/scripts/ds_trace_analysis/delivery/test_ds_trace_delivery_validation.py",
                 "tests/scripts/ds_trace_analysis/pipeline/test_ds_trace_pipeline_preflight.py",
                 "tests/scripts/ds_trace_analysis/pipeline/test_ds_trace_stage_resume.py"]
        pipeline = [sys.executable, str(root / "tools/trace/run_trace_pipeline.py"),
                    "--analyzer-source", str(source), "--analyzer-patch-sha256", PATCH,
                    "--input-layout", "raw_logs", "--source-head", BASE,
                    "--source-base", "e01cbd102eed17ea5488dca21f3234d2e29884b7",
                    "--work-dir", str(args.work_dir), "--jobs", "1"]
        collection = root / "artifacts/perf02-trace-inputs/collection.receipt.json"
        data = json.loads(collection.read_text())
        assert data["status"] == "complete" and len(data["runs"]) == 6
        for run in data["runs"]:
            pipeline += ["--run", run["id"] + "=" + str(collection.parent / run["id"])]
        if args.resume:
            pipeline.append("--resume")
        for name, argv in (("tests", [sys.executable, "-m", "pytest", "-q", *tests]),
                           ("trace-wrapper", pipeline)):
            started = time.monotonic()
            with (job / (name + ".stdout.log")).open("w") as out, (job / (name + ".stderr.log")).open("w") as err:
                result = subprocess.run(argv, cwd=source, env=env, stdout=out, stderr=err)
            step = {"label": name, "argv": argv, "exit_code": result.returncode,
                    "wall_seconds": time.monotonic() - started}
            save(job / (name + ".execution.json"), step)
            receipt["steps"].append(step)
            if result.returncode:
                raise RuntimeError(name + " failed; full stdout/stderr retained")
        receipt["status"] = "generated_browser_pending"
        return 0
    except Exception as error:
        receipt.update(status="failed", error=str(error))
        return 1
    finally:
        receipt["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        save(job / "analysis-job.receipt.json", receipt)
        print(json.dumps(receipt, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
