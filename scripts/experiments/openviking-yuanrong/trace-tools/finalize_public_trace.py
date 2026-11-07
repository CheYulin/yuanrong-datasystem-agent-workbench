#!/usr/bin/env python3
"""Create a separate public presentation generation without changing analysis models."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile

STYLE = '<style id="public-revision-wrap">#source{overflow-wrap:anywhere;word-break:break-word}</style>'


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def write_atomic(path, data):
    temporary = path.with_name(path.name + ".incoming")
    temporary.write_text(data)
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--source-archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    assert source.is_dir() and args.source_archive.is_file()
    assert not output.exists() and not args.archive.exists() and not args.receipt.exists()
    assert not output.is_relative_to(source) and not source.is_relative_to(output)
    assert all(not path.is_symlink() for path in source.rglob("*"))
    source_index_hash = digest(source / "index.html")
    # Unchanged generated assets share immutable data; atomic replacements break links.
    shutil.copytree(source, output, copy_function=os.link)
    index = output / "index.html"
    html = index.read_text()
    assert STYLE not in html and "</head>" in html
    write_atomic(index, html.replace("</head>", STYLE + "</head>", 1))
    assert digest(source / "index.html") == source_index_hash
    changed = []
    for path in sorted(source.rglob("*")):
        if path.is_file():
            relative = str(path.relative_to(source))
            if digest(path) != digest(output / relative):
                changed.append(relative)
    assert changed == ["index.html"], changed
    overlay = {"status": "presentation_overlay_applied_browser_pending",
               "source_archive_sha256": digest(args.source_archive),
               "original_index_sha256": source_index_hash,
               "final_index_sha256": digest(index), "changed_source_files": changed,
               "style": STYLE, "analysis_models_changed": False,
               "reason": "Actual long analyzer patch revision overflowed a390px overview fixture; wrap its provenance text"}
    write_atomic(output / "FINAL-PRESENTATION.json", json.dumps(overlay, ensure_ascii=False, indent=2) + "\n")
    files = [{"path": str(path.relative_to(output)), "bytes": path.stat().st_size, "sha256": digest(path)}
             for path in sorted(output.rglob("*")) if path.is_file()]
    write_atomic(output / "PUBLIC-FILES.json", json.dumps({"scope": "all final files except this inventory itself", "files": files}, indent=2) + "\n")
    with tarfile.open(args.archive, "w:gz") as archive:
        for path in sorted(output.rglob("*")):
            if path.is_file():
                archive.add(path, arcname=str(path.relative_to(output)), recursive=False)
    final_files = [path for path in output.rglob("*") if path.is_file()]
    receipt = {**overlay, "output": str(output), "archive": str(args.archive),
               "archive_sha256": digest(args.archive), "archive_bytes": args.archive.stat().st_size,
               "files": len(final_files), "bytes": sum(path.stat().st_size for path in final_files),
               "html_pages": sum(path.suffix == ".html" for path in final_files)}
    write_atomic(args.receipt, json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    main()
