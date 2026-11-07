#!/usr/bin/env python3
"""Verify exact archived member bytes and enumerate compression/header metadata differences."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import tarfile


def digest(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(block)
    return h.hexdigest()


def inventory(path):
    with path.open("rb") as f:
        compressed_sha = digest(f)
    with path.open("rb") as f:
        header = f.read(10)
    members, metadata = {}, {}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            if member.name in members:
                raise ValueError("Duplicate archive member: " + member.name)
            stream = archive.extractfile(member) if member.isfile() else None
            members[member.name] = {"size": member.size, "type": member.type.decode("ascii"),
                                    "linkname": member.linkname, "content_sha256": digest(stream) if stream else None}
            metadata[member.name] = {"mtime": member.mtime, "mode": member.mode, "uid": member.uid, "gid": member.gid,
                                      "uname": member.uname, "gname": member.gname, "pax_headers": member.pax_headers}
    with gzip.open(path, "rb") as f:
        tar_sha = digest(f)
    return {"compressed_bytes": path.stat().st_size, "compressed_sha256": compressed_sha,
            "gzip_mtime": struct.unpack("<I", header[4:8])[0], "uncompressed_tar_sha256": tar_sha,
            "members": members, "header_metadata": metadata}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original-root", type=Path, required=True)
    p.add_argument("--patched-root", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    validation = json.loads((a.original_root / "pipeline.validation.json").read_text())
    records = []
    for run in validation["runs"]:
        paths = []
        for root in (a.original_root, a.patched_root):
            checkpoint = json.loads((root / "runs" / run / "pipeline.checkpoint.json").read_text())
            paths.append(root / checkpoint["result"]["run"]["input_archive"])
        left, right = map(inventory, paths)
        different_members = [name for name in sorted(left["members"].keys() | right["members"].keys())
                             if left["members"].get(name) != right["members"].get(name)]
        different_headers = [{"member": name, "original": left["header_metadata"].get(name),
                              "patched": right["header_metadata"].get(name)}
                             for name in sorted(left["header_metadata"].keys() | right["header_metadata"].keys())
                             if left["header_metadata"].get(name) != right["header_metadata"].get(name)]
        public = lambda value: {key: val for key, val in value.items() if key not in ("members", "header_metadata")}
        records.append({"run": run, "original_path": str(paths[0]), "patched_path": str(paths[1]),
                        "original": public(left), "patched": public(right),
                        "member_count": len(left["members"]), "all_member_bytes_equal": not different_members,
                        "different_member_names": different_members, "header_metadata_differences": different_headers,
                        "member_inventory_sha256": hashlib.sha256(json.dumps(left["members"], sort_keys=True).encode()).hexdigest()})
    result = {"schema_version": 1, "all_member_bytes_equal": all(r["all_member_bytes_equal"] for r in records), "records": records}
    with a.output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
