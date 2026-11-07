#!/usr/bin/env python3
"""Independently verify every inherited browser check in the frozen final receipt."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

APPROVED = {
    "eaae461ec61e815c54dcac9f1ec9357897299fbeea7652bceb45f16170948119": "strict Registry/layout, three widths, filters, selected Trace and real download; fixed100ms search wait",
    "041c46caa158fb53287036311afde099cfa19ee170e0ce2f3c1097610d89f12f": "same expected counts and Registry gates; condition-based asynchronous wait, timing and explicit inheritance",
}


def digest(path):
    h=hashlib.sha256()
    with path.open("rb")as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):h.update(block)
    return h.hexdigest()


def assets(root):
    return {str(p.relative_to(root)):digest(p)for p in sorted((root/"assets").rglob("*"))if p.is_file()}


def loopback(receipt):
    assert receipt.get("requested_base_url")is None,"Public or custom URL checks cannot inherit local checks"
    u=urlsplit(receipt["actual_base_url"])
    assert u.scheme=="http"and u.hostname=="127.0.0.1"and u.path=="/"and u.port and not u.query and not u.fragment


def interactions(check):
    value=check["interactions"]
    if check["kind"]=="overview":
        assert value["run_filter"]=="passed"and value["summary_download"]["bytes"]>0
    elif value.get("trace_interaction")=="not_applicable_no_rows":
        assert check["kind"]in("read","write")and"-off-"in check["run"]
        for width in check["widths"]:
            table=next(item for item in width["states"]if item["id"]=="trace-table")
            assert table["sourceCount"]==table["matchedCount"]==0
    else:
        assert value["trace_click"]=="passed"and value["selected_trace"]
        assert value["filter_reset"]in("passed","operation_selector_checked")
        assert value["download"]["bytes"]>0 and value["download"]["selected_trace_verified"]is True


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in("qa","prior","prior-validator","current-validator","output"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();assert not a.output.exists()
    current=json.loads(a.qa.read_text());prior=json.loads(a.prior.read_text())
    assert current["status"]=="passed"and current["coverage_mode"]=="complete"
    assert len(current["checks"])==current["expected_full_pages"]==25
    old_hash,new_hash=digest(a.prior_validator),digest(a.current_validator)
    assert old_hash==prior["validator_sha256"]and old_hash in APPROVED
    assert new_hash==current["validator_sha256"]and new_hash in APPROVED
    for key in("browser_version","chromium_executable","playwright_module"):
        assert current[key]==prior[key],key+" changed"
    loopback(current);loopback(prior)
    root,old=Path(current["source"]),Path(prior["source"])
    assert assets(root)==assets(old),"Asset names or bytes changed"
    current_package=json.loads((root/"package.manifest.json").read_text())
    old_package=json.loads((old/"package.manifest.json").read_text())
    assert current_package["files"]==old_package["files"],"Relative mappings changed"
    frozen={v["path"]:v for v in json.loads((old/"PUBLIC-FILES.json").read_text())["files"]}
    by_file={v["file"]:v for v in prior["checks"]};proofs=[]
    assert len({c["file"]for c in current["checks"]})==25
    for check in current["checks"]:
        assert check["status"]=="passed"and not check["errors"]and not check["missing"]
        assert {v["width"]for v in check["widths"]}=={1440,900,390}
        assert all(v["valid"]and not v["overflow"]for v in check["widths"])
        interactions(check)
        if not check.get("reused_from"):continue
        assert Path(check["reused_from"]).resolve()==a.prior.resolve()
        before=by_file[check["file"]]
        assert before["status"]=="passed"and not before["errors"]and not before["missing"]
        assert before["kind"]==check["kind"]and before["run"]==check["run"]
        assert {v["width"]for v in before["widths"]}=={1440,900,390}
        assert all(v["valid"]and not v["overflow"]for v in before["widths"])
        interactions(before)
        h=digest(old/check["file"])
        assert h==frozen[check["file"]]["sha256"]==digest(root/check["file"])==check["source_sha256"]
        assert check["reuse_proof"]["prior_validator_sha256"]==old_hash
        for record in(before,check):
            url=urlsplit(record["url"]);assert url.hostname=="127.0.0.1"and not url.query and not url.fragment
            assert url.path=="/"+record["file"]
        proofs.append({"file":check["file"],"kind":check["kind"],"run":check["run"],"html_sha256":h,"gate_and_environment":True,"interaction_evidence":True})
    result={"status":"passed","qa_sha256":digest(a.qa),"prior_qa_sha256":digest(a.prior),
            "prior_gate_sha256":old_hash,"current_gate_sha256":new_hash,
            "reviewed_gate_compatibility":{old_hash:APPROVED[old_hash],new_hash:APPROVED[new_hash]},
            "environment_identical":True,"loopback_only_empty_query":True,"full_asset_names_and_bytes_identical":True,
            "pages":25,"inherited_pages":len(proofs),"newly_executed_pages":25-len(proofs),"proofs":proofs}
    a.output.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps({k:v for k,v in result.items()if k!="proofs"}))


if __name__=="__main__":main()
