#!/usr/bin/env python3
"""Snapshot complete logical Runs and invoke the pinned DataSystem Trace pipeline.
This wrapper never creates benchmark data, changes the runtime, or publishes reports.
"""
import argparse
import collections
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import time

ISSUES = ["https://gitcode.com/openeuler/yuanrong-datasystem/issues/1176",
          "https://gitcode.com/openeuler/yuanrong-datasystem/issues/1284"]
PR_URL = "https://gitcode.com/openeuler/yuanrong-datasystem/merge_requests/2485"
STAGES = ("triage", "evidence", "bottleneck", "write", "numa", "issues")
SHA_RE = re.compile(r"[0-9a-f]{40}\Z")
RUN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".incoming")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def git_root(path):
    for parent in (path, *path.parents):
        if (parent / ".git").exists():
            return parent
    return None


def source_revision(repo):
    result = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                            capture_output=True, text=True, check=True)
    return result.stdout.strip()


def inventory(root):
    files, aliases = [], []
    for path in sorted(root.rglob("*")):
        relative = str(path.relative_to(root))
        if path.is_symlink():
            target = path.resolve(strict=True)
            if not target.is_relative_to(root):
                raise ValueError(f"Run symlink escapes its root: {relative}; copy its target into the Run first")
            aliases.append({"path": relative, "target": str(target.relative_to(root)), "kind": "alias"})
        elif path.is_file():
            files.append({"path": relative, "bytes": path.stat().st_size, "sha256": digest(path)})
        elif not path.is_dir():
            raise ValueError(f"Run contains a non-regular input: {relative}")
    if not files:
        raise ValueError(f"Run contains no regular log files: {root}")
    return {"files": files, "aliases": aliases,
            "bytes": sum(item["bytes"] for item in files)}


def snapshot(run_id, source, archive_root, resume):
    if source.is_file():
        if not tarfile.is_tarfile(source):
            raise ValueError(f"Run file must be a readable tar archive, not an individual Trace: {source}")
        fingerprint = {"source": str(source), "source_sha256": digest(source),
                       "source_bytes": source.stat().st_size}
        suffix = ".tar.gz" if source.suffix in {".gz", ".tgz"} else ".tar"
        archive = archive_root / (run_id + suffix)
        receipt = archive_root / (run_id + ".snapshot.json")
        if archive.exists() or receipt.exists():
            if not resume or not (archive.exists() and receipt.exists()):
                raise ValueError(f"Existing snapshot requires --resume and a complete receipt: {run_id}")
            saved = json.loads(receipt.read_text(encoding="utf-8"))
            if any(saved.get(key) != value for key, value in fingerprint.items()) or saved["archive_sha256"] != digest(archive):
                raise ValueError(f"Run archive changed: {run_id}; use a new work directory")
            return archive, saved
        archive_root.mkdir(parents=True, exist_ok=True)
        temporary = archive.with_name(archive.name + ".incoming")
        try:
            shutil.copyfile(source, temporary)
            if digest(source) != fingerprint["source_sha256"] or digest(temporary) != fingerprint["source_sha256"]:
                raise ValueError(f"Run archive changed during copy: {run_id}")
            temporary.replace(archive)
        finally:
            temporary.unlink(missing_ok=True)
        saved = {**fingerprint, "archive_sha256": digest(archive), "archive_bytes": archive.stat().st_size}
        dump(receipt, saved)
        return archive, saved
    if not source.is_dir():
        raise ValueError(f"Run directory/archive is missing: {source}")
    before = inventory(source)
    archive = archive_root / (run_id + ".tar.gz")
    receipt = archive_root / (run_id + ".snapshot.json")
    if archive.exists() or receipt.exists():
        if not resume or not (archive.exists() and receipt.exists()):
            raise ValueError(f"Existing snapshot requires --resume and a complete receipt: {run_id}")
        saved = json.loads(receipt.read_text(encoding="utf-8"))
        if saved["inventory"] != before or saved["archive_sha256"] != digest(archive):
            raise ValueError(f"Run input or archived bytes changed: {run_id}; use a new work directory")
        return archive, saved
    archive_root.mkdir(parents=True, exist_ok=True)
    temporary = archive.with_name(archive.name + ".incoming")
    try:
        with tarfile.open(temporary, "w:gz", dereference=False) as output:
            for item in before["files"]:
                output.add(source / item["path"], arcname=item["path"], recursive=False)
        after = inventory(source)
        if before != after:
            raise ValueError(f"Run changed while being archived: {run_id}; stop writers and retry")
        temporary.replace(archive)
    finally:
        temporary.unlink(missing_ok=True)
    saved = {"source": str(source), "inventory": before,
             "archive_sha256": digest(archive), "archive_bytes": archive.stat().st_size,
             "alias_policy": "internal symlink aliases omitted; their regular targets retained once"}
    dump(receipt, saved)
    return archive, saved


def execute(command, cwd, attempt, name):
    started = time.monotonic()
    print("+ " + shlex.join(command), flush=True)
    with (attempt / (name + ".stdout.log")).open("w", encoding="utf-8") as out, \
            (attempt / (name + ".stderr.log")).open("w", encoding="utf-8") as err:
        result = subprocess.run(command, cwd=cwd, stdout=out, stderr=err, check=False)
    record = {"argv": command, "cwd": str(cwd), "exit_code": result.returncode,
              "wall_seconds": round(time.monotonic() - started, 6),
              "stdout": str(attempt / (name + ".stdout.log")),
              "stderr": str(attempt / (name + ".stderr.log"))}
    dump(attempt / (name + ".execution.json"), record)
    if result.returncode:
        raise RuntimeError(f"{name} failed ({result.returncode}); see {record['stderr']}")
    return record


def audit(report, expected_runs):
    validation_path = report / "pipeline.validation.json"
    if not validation_path.exists():
        return {"structurally_valid": False, "missing": [str(validation_path)]}
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    rows = []
    for run_id in expected_runs:
        row = validation.get("runs", {}).get(run_id, {})
        missing = [stage for stage in STAGES if stage not in row]
        failed = [stage for stage in STAGES if stage in row and row[stage].get("valid") is not True]
        unknown = collections.Counter()
        model_summaries = {}
        publication = Path(validation.get("suite", {}).get("analysis", "")).parent
        for name in ("evidence.json", "issues.analysis.json"):
            path = publication / "runs" / run_id / name
            if path.exists():
                model = json.loads(path.read_text(encoding="utf-8"))
                model_summaries[name] = {key: model[key] for key in ("coverage", "counts", "limitations") if key in model}
                for item in model.get("issues", []):
                    unknown.update(item.get("missing_evidence", []))
        rows.append({"id": run_id, "missing_stages": missing, "failed_stages": failed,
                     "observed_missing_evidence_reasons": dict(unknown), "models": model_summaries})
    valid = validation.get("valid") is True and all(not r["missing_stages"] and not r["failed_stages"] for r in rows)
    return {"structurally_valid": valid, "pipeline_validation": str(validation_path), "runs": rows,
            "browser_validated": False,
            "note": "Structural checks do not prove runtime version, full collection, causal attribution, or browser delivery."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analyzer-source", type=Path, required=True)
    parser.add_argument("--source-head", required=True, help="Verified runtime/source reference SHA, not inferred from analyzer")
    parser.add_argument("--source-base", required=True, help="Verified source baseline/reference SHA")
    parser.add_argument("--run", action="append", required=True, metavar="ID=DIR_OR_TAR")
    parser.add_argument("--work-dir", type=Path, required=True, help="Artifacts outside Git repositories and all input trees")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--input-layout", choices=("classified_traces", "raw_logs"), default="classified_traces")
    parser.add_argument("--analyzer-patch-sha256", help="Expected git diff --binary HEAD SHA256 in an isolated analysis checkout")
    parser.add_argument("--run-metadata", type=Path, help="JSON Run ID mapping; descriptive upstream fields only")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be a positive integer; auto requires separately measured stage estimates")
    if not SHA_RE.fullmatch(args.source_head) or not SHA_RE.fullmatch(args.source_base):
        parser.error("source-head and source-base must be explicit 40-character Git SHAs")
    repo = args.analyzer_source.expanduser().resolve(strict=True)
    patch = subprocess.run(["git", "-C", str(repo), "diff", "--binary", "HEAD"],
                           capture_output=True, check=True).stdout
    patch_sha256 = hashlib.sha256(patch).hexdigest() if patch else None
    if args.analyzer_patch_sha256 and args.analyzer_patch_sha256 != patch_sha256:
        parser.error("analyzer patch differs from the recorded expected SHA256")
    entry = repo / "scripts/ds_trace_analysis.py"
    if not entry.is_file():
        parser.error("analyzer source does not contain scripts/ds_trace_analysis.py")
    work = args.work_dir.expanduser().resolve()
    if git_root(work):
        parser.error("work-dir must be outside a Git repository")
    runs = {}
    for value in args.run:
        run_id, separator, path = value.partition("=")
        if not separator or not RUN_RE.fullmatch(run_id) or run_id in {".", ".."} or run_id in runs:
            parser.error("each --run requires a unique safe ID=DIR_OR_TAR")
        source = Path(path).expanduser().resolve(strict=True)
        if git_root(source) or source.is_relative_to(work) or work.is_relative_to(source):
            parser.error("Run input must be outside Git repositories and disjoint from work-dir")
        runs[run_id] = source
    metadata = json.loads(args.run_metadata.read_text()) if args.run_metadata else {}
    allowed = {"label", "implementation", "local_cache", "placement", "read_path", "size", "load", "client_shape"}
    if not isinstance(metadata, dict) or set(metadata) - set(runs):
        parser.error("run-metadata must map only configured Run IDs")
    for run_id, fields in metadata.items():
        if not isinstance(fields, dict) or set(fields) - allowed:
            parser.error("run-metadata contains unsupported fields")
        if "local_cache" in fields and fields["local_cache"] is not None and type(fields["local_cache"]) is not bool:
            parser.error("local_cache must be boolean or null")
    work.mkdir(parents=True, exist_ok=True)
    with (work / ".wrapper.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        attempt = work / "attempts" / stamp
        attempt.mkdir(parents=True)
        result = {"started_at_utc": stamp, "analyzer_revision": source_revision(repo),
                  "analyzer_patch_sha256": patch_sha256,
                  "source_head": args.source_head, "source_base": args.source_base,
                  "pr": 2485, "pr_url": PR_URL, "issue_urls": ISSUES,
                  "steps": [], "complete": False}
        try:
            snapshots = {run_id: snapshot(run_id, path, work / "archives", args.resume)
                         for run_id, path in runs.items()}
            manifest = {"schema_version": 1, "title": "Small-file KV diagnostic Trace",
                        "source_head": args.source_head, "source_base": args.source_base, "pr": 2485,
                        "analysis_references": {"pr_url": PR_URL, "issue_urls": ISSUES},
                        "runs": [{"id": run_id, "label": run_id, "inputs": [str(item[0])],
                                  "input_archive": str(item[0]), "top": 0}
                                 for run_id, item in snapshots.items()]}
            for config in manifest["runs"]:
                config.update(metadata.get(config["id"], {}))
            if args.input_layout == "raw_logs":
                for config in manifest["runs"]:
                    config["input_layout"] = "raw_logs"
                manifest["sampling"] = {"kind": "complete_raw_log_runs", "max_per_band": 0,
                                        "note": "独立逻辑Run的完整已采集日志；不按耗时/成功与否抽样。测量调用、准备/校验调用、SDK Trace与RPC事件分母独立。"}
            if patch_sha256:
                manifest["tool_head"] = source_revision(repo) + "+analysis-patch-" + patch_sha256
                manifest["analysis_patch_sha256"] = patch_sha256
                manifest["source_note"] = ("Runtime SDK保持官方主干；分析器为同基线的独立兼容补丁。"
                                           "官方未修改流水线的suite输入契约失败已单独保留；此输出不表示官方主干全流程通过。")
            manifest_path = work / "pipeline.manifest.json"
            if manifest_path.exists():
                if not args.resume or json.loads(manifest_path.read_text(encoding="utf-8")) != manifest:
                    raise ValueError("Existing manifest differs or --resume was omitted; use a new work directory")
            else:
                dump(manifest_path, manifest)
            dump(attempt / "input-snapshots.json", {key: value[1] for key, value in snapshots.items()})
            base = [sys.executable, str(entry), "pipeline", "--manifest", str(manifest_path)]
            result["steps"].append(execute(base + ["--preflight-only"], repo, attempt, "preflight"))
            if not args.preflight_only:
                command = base + ["--output", str(work / "report"), "--jobs", str(args.jobs)]
                if args.resume:
                    command.append("--resume")
                result["steps"].append(execute(command, repo, attempt, "pipeline"))
                result["audit"] = audit(work / "report", runs)
                dump(work / "trace-audit.json", result["audit"])
                if not result["audit"]["structurally_valid"]:
                    raise RuntimeError("Pipeline structural audit failed; inspect trace-audit.json")
                result["complete"] = True
            result["status"] = "preflight_only" if args.preflight_only else "analysis_generated_browser_pending"
            print(json.dumps({"work_dir": str(work), "status": result["status"],
                              "report_entry": str(work / "report/index.html")}, ensure_ascii=False), flush=True)
            return 0
        except Exception as error:
            result["status"] = "failed"
            result["error"] = str(error)
            if (work / "report/pipeline.validation.json").is_file():
                result["audit"] = audit(work / "report", runs)
                dump(attempt / "trace-audit.json", result["audit"])
                dump(work / "trace-audit.json", result["audit"])
            print(str(error), file=sys.stderr)
            return 1
        finally:
            dump(attempt / "wrapper.receipt.json", result)
            dump(work / "wrapper.latest.json", result)


if __name__ == "__main__":
    raise SystemExit(main())
