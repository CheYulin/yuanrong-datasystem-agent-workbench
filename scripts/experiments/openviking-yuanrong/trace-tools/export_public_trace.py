#!/usr/bin/env python3
"""Export complete report views while retaining original raw archives on the lab host."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tarfile


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def numbers(value, prefix=""):
    if isinstance(value, dict):
        return [(path, item) for key, child in value.items() if key != "raw_input_archives"
                for path, item in numbers(child, prefix + "/" + key)]
    if isinstance(value, list):
        return [(path, item) for index, child in enumerate(value)
                for path, item in numbers(child, prefix + "/" + str(index))]
    return [(prefix, value)] if isinstance(value, (int, float)) and not isinstance(value, bool) else []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analyzer-source", type=Path, required=True)
    parser.add_argument("--report-root", type=Path, required=True)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--expected-runs", type=int, default=6)
    args = parser.parse_args()
    sys.path.insert(0, str(args.analyzer_source.resolve() / "scripts"))
    from trace_analysis.delivery_validation import validate_pipeline_bundle
    from trace_analysis.orchestration.publication import current_publication
    from trace_analysis.render_bundle import render_run
    from trace_analysis.suite import write_outputs
    from trace_analysis.packaging import export

    report, stage, output = args.report_root.resolve(), args.staging.resolve(), args.output.resolve()
    for path in (stage, output, args.archive):
        if path.exists():
            raise ValueError("Refusing to overwrite existing export: " + str(path))
    checked = validate_pipeline_bundle(report)
    if not checked["valid"]:
        raise ValueError("Source pipeline is not valid: " + json.dumps(checked))
    publication = current_publication(report)
    if publication is None:
        raise ValueError("Source must have a sealed publication")
    source = publication["directory"]
    protected = (report, source)
    export_paths = (stage, output, args.archive.resolve())
    for candidate in export_paths:
        if any(candidate.is_relative_to(parent) or parent.is_relative_to(candidate) for parent in protected):
            raise ValueError("Export must be disjoint from the original sealed report")
    for index, left in enumerate(export_paths):
        if any(left.is_relative_to(right) or right.is_relative_to(left) for right in export_paths[index + 1:]):
            raise ValueError("Export staging, output and archive must be disjoint")
    manifest = json.loads((source / "suite.manifest.json").read_text())
    suite = json.loads((source / "suite.analysis.json").read_text())
    if len(manifest["runs"]) != args.expected_runs:
        raise ValueError("Unexpected logical Run population")
    stage.mkdir(parents=True)
    receipts = []

    def copy(relative):
        original_path = source / relative
        if original_path.is_symlink():
            raise ValueError("Symlink is not an approved public model: " + relative)
        src, dst = original_path.resolve(), (stage / relative).resolve()
        if not src.is_relative_to(source) or not dst.is_relative_to(stage) or not src.is_file():
            raise ValueError("Invalid public model dependency: " + relative)
        dst.parent.mkdir(parents=True, exist_ok=True)
        before = sha(src)
        shutil.copyfile(src, dst)
        if sha(src) != before or sha(dst) != before:
            raise ValueError("Sealed source changed during public copy: " + relative)
        return src, dst

    for config in manifest["runs"]:
        for field in ("triage_json", "evidence_json", "analysis_json", "write_analysis_json",
                      "numa_analysis_json", "issues_analysis_json"):
            src, dst = copy(config[field])
            original = json.loads(src.read_text())
            public = json.loads(dst.read_text())
            if field == "analysis_json":
                public.get("metadata", {}).pop("raw_input_archives", None)
                dst.write_text(json.dumps(public, ensure_ascii=False))
                public = json.loads(dst.read_text())
            else:
                assert sha(src) == sha(dst), "Unchanged public model is not byte-identical"
            original_numbers, public_numbers = numbers(original), numbers(public)
            assert original_numbers == public_numbers, "Analysis numeric data changed"
            receipts.append({"run": config["id"], "field": field, "source_sha256": sha(src),
                             "public_model_sha256": sha(dst), "numeric_entries": len(original_numbers),
                             "numeric_sha256": hashlib.sha256(json.dumps(original_numbers).encode()).hexdigest(),
                             "numeric_agreement": True,
                             "change": "raw archive download metadata removed" if field == "analysis_json" else "byte-identical"})
        copy(str(Path(config["triage_json"]).parent / "manifest.json"))
        for relative in config.get("stage_provenance", {}).values():
            copy(relative)
        render_run(config, stage)

    for run in suite["runs"]:
        config = next(item for item in manifest["runs"] if item["id"] == run["id"])
        for field, value in config.items():
            if field.endswith(("_json", "_report")) or field == "input_archive":
                run[field] = value

    # The public copy has independent provenance; the sealed source remains immutable.
    (stage / "suite.manifest.json").write_text(json.dumps(manifest, ensure_ascii=False))
    gate = json.loads((report / "pipeline.validation.json").read_text())
    gate["public_export"] = {"sealed_source": str(source), "raw_archives_included": False}
    (stage / "pipeline.validation.json").write_text(json.dumps(gate, ensure_ascii=False))
    write_outputs(suite, stage / "index.html", stage / "suite.analysis.json", force=False)
    note = ('<div role="note" class="public-export-note" style="position:relative;padding:12px;margin:12px;border:1px solid #cbd5e1;background:#f1f5f9;'
            'font:14px sans-serif">公共分析副本：所有Run与分析数值完整保留；原始日志归档、运行配置和凭据留在实验主机。'
            '页面可下载保留的逐Trace证据。分析器包含明确标注的独立兼容补丁；官方原版suite失败记录另存。</div>')
    for page in stage.rglob("*.html"):
        text = page.read_text()
        text, count = re.subn(r"<body([^>]*)>", lambda match: match.group(0) + note, text, count=1)
        assert count == 1
        page.write_text(text)
    public_check = validate_pipeline_bundle(stage)
    if not public_check["valid"]:
        raise ValueError("Public model delivery invalid: " + json.dumps(public_check))
    result = export(stage, output, ["index.html"], manifest=stage / "suite.manifest.json")
    if result["html_pages"] != args.expected_runs * 4 + 1:
        raise ValueError("Incomplete report page count: " + str(result["html_pages"]))
    approved_sources = {"index.html", "suite.analysis.json"}
    for config in manifest["runs"]:
        approved_sources.update(config[field] for field in ("triage_report", "bottleneck_report",
            "write_bottleneck_report", "numa_report", "triage_json", "evidence_json", "analysis_json",
            "write_analysis_json", "numa_analysis_json", "issues_analysis_json"))
        approved_sources.add("runs/" + config["id"] + "/run.summary.json")
    unexpected_sources = set(result["files"]) - approved_sources
    if unexpected_sources:
        raise ValueError("Generated page selected an unapproved dependency: " + str(sorted(unexpected_sources)))
    approved_outputs = set(result["files"].values()) | set(result["third_party_notices"]) | {"package.manifest.json"}
    forbidden = []
    for path in output.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(output).as_posix()
        generated_asset = bool(re.fullmatch(r"assets/[0-9a-f]{64}\.(css|js|json)", relative))
        if relative not in approved_outputs and not generated_asset:
            forbidden.append(relative)
    if forbidden:
        raise ValueError("Raw/runtime artifact copied: " + str(forbidden))
    receipt = {"status": "exported_browser_pending", "sealed_source_validation": checked,
               "public_validation": public_check, "source_publication": str(source),
               "source_publication_sha256": sha(source / "publication.json"),
               "scope": "All six Runs x four templates plus overview; original raw archives/configs/credentials excluded",
               "models": receipts, "package": result, "browser_validated": False}
    (output / "PUBLIC-EXPORT.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    args.archive.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(args.archive, "w:gz") as archive:
        for path in sorted(output.rglob("*")):
            if path.is_file():
                archive.add(path, arcname=str(path.relative_to(output)), recursive=False)
    print(json.dumps({"output": str(output), "archive": str(args.archive), "archive_sha256": sha(args.archive),
                      "archive_bytes": args.archive.stat().st_size, "html_pages": result["html_pages"],
                      "status": receipt["status"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
