#!/usr/bin/env python3
"""Create a separate display generation with truthful empty read/URMA charts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atom(path, text):
    temporary = path.with_name(path.name + ".incoming")
    temporary.write_text(text)
    temporary.replace(path)


def block_hash(text, start, end):
    left = text.index(start) + len(start)
    right = text.index(end, left)
    return hashlib.sha256(text[left:right].encode()).hexdigest()


HELPER = """function emptyReadChart(id,message){
  const chart=chartAt(id);
  chart.setOption({series:[],graphic:[{type:'text',left:'center',top:'middle',style:{text:message,fill:'#667085',font:'12px Microsoft YaHei'}}]},true);
}
"""


def transform(text):
    def replace(old, new):
        nonlocal text
        assert text.count(old) == 1, "Unexpected renderer version: " + old[:90]
        text = text.replace(old, new, 1)

    replace("function renderStageShare(){", HELPER + "function renderStageShare(){\n  if(!scopeRows().length){emptyReadChart('stage-share-chart',ROWS.length?'当前筛选无 GET Trace':'本 Run 无 SDK GET Trace；阶段耗时不适用');return}")
    replace("function renderReadTraceStages(row){", "function renderReadTraceStages(row){\n  if(!row){emptyReadChart('read-selected-stage-chart',ROWS.length?'当前筛选未选中 Trace':'本 Run 无 SDK GET Trace；选中阶段不适用');$('read-selected-judgment').textContent='无选中 Trace；不绘制占位耗时';$('read-selected-wr-scope').textContent='';return}")
    replace("if(!URMA_ROWS.length){$('urma-summary-text')", "if(!URMA_ROWS.length){for(const id of ['urma-time-chart','urma-worker-chart'])emptyReadChart(id,'本 Run 未观测 URMA 事件；不以 0ms 填充');$('urma-summary-text')")
    replace("legend:{type:'scroll',top:0,left:8,right:8,data:problems}",
            "legend:{type:'scroll',top:0,left:8,right:8,data:problems.length?problems:['档位Trace计数']}")
    replace("series:problems.map(problem=>({name:problem,type:'bar',stack:'trace-count',data:segments.map(item=>item.problem_counts[problem]||0),barMaxWidth:72}))",
            "series:problems.length?problems.map(problem=>({name:problem,type:'bar',stack:'trace-count',data:segments.map(item=>item.problem_counts[problem]||0),barMaxWidth:72})):[{name:'档位Trace计数',type:'bar',data:segments.map(item=>item.trace_count),barMaxWidth:72}]")
    replace("<br>Client p50 ${fmt(item.client_p50_ms)} / p90 ${fmt(item.client_p90_ms)}<br>主问题",
            "<br>${item.trace_count?`Client p50 ${fmt(item.client_p50_ms)} / p90 ${fmt(item.client_p90_ms)}`:'无该档 Trace；耗时未观测'}<br>主问题")
    replace("const chart=chartAt('time-segment-chart'),problems=", "if(!covered)$('time-segment-scope').innerHTML+=`<br><b>计数口径：</b>下图为五个定义档位的 Trace 计数，均为 0；不是五条请求，也不是测得 0ms。${ROWS.length?'低于5ms的GET另计，不纳入此图。':'本Run无SDK GET，读取耗时不适用。'}`;\n  const chart=chartAt('time-segment-chart'),problems=")
    replace("function renderKpis(){const k=", "function renderKpis(){if(!ROWS.length){const items=[['唯一 Trace',0],['Client p50','不适用（无SDK GET）'],['Client p90','不适用（无SDK GET）'],['Client p99','不适用（无SDK GET）'],['失败',0],['本节点 SHM',0]];$('kpis').innerHTML=items.map(([a,b])=>`<div class=\"kpi\"><span>${a}</span><b>${b}</b></div>`).join('');return}const k=")
    return text


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--source-archive", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--receipt", type=Path, required=True)
    a = p.parse_args()
    source, output = a.source.resolve(), a.output.resolve()
    assert source.is_dir() and a.source_archive.is_file()
    assert not output.exists() and not a.archive.exists() and not a.receipt.exists()
    assert not output.is_relative_to(source) and not source.is_relative_to(output)
    assert all(not path.is_symlink() for path in source.rglob("*"))
    shutil.copytree(source, output, copy_function=os.link)
    proofs = []
    for path in sorted(source.glob("runs/*/bottleneck.local.html")):
        original = path.read_text()
        fixed = transform(original)
        pieces = {name: (start, end) for name, start, end in (
            ("ALL_ROWS", "const ALL_ROWS=", ";\nconst READ_SCOPES="),
            ("READ_SCOPES", "const READ_SCOPES=", ";\nconst readTopParam="),
            ("registry_engine_and_contract", "window.REPORT_COMPONENT_REGISTRY", "</script>"))}
        hashes = {name: block_hash(original, start, end) for name, (start, end) in pieces.items()}
        assert all(block_hash(fixed, *pieces[name]) == h for name, h in hashes.items())
        target = output / path.relative_to(source)
        atom(target, fixed)
        proofs.append({"file": str(path.relative_to(source)), "before_sha256": digest(path),
                       "after_sha256": digest(target), "unchanged_model_blocks": hashes})
        print(json.dumps({"patched": str(path.relative_to(source)), "model_blocks_unchanged": True}), flush=True)
    assert len(proofs) == 6
    changed = []
    for path in sorted(source.rglob("*")):
        if path.is_file() and digest(path) != digest(output / path.relative_to(source)):
            changed.append(str(path.relative_to(source)))
    assert changed == [row["file"] for row in proofs]
    receipt = {"status": "display_generation_created_browser_pending", "source_archive_sha256": digest(a.source_archive),
               "patch_scope": "Empty GET stage/selected/URMA views and explicit five-bin Trace COUNT zeros; no artificial duration samples",
               "model_bytes_changed": False, "registry_engine_and_contract_changed": False,
               "changed_source_files": changed, "proofs": proofs}
    atom(output / "EMPTY-READ-PRESENTATION.json", json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    files = [{"path": str(path.relative_to(output)), "bytes": path.stat().st_size, "sha256": digest(path)}
             for path in sorted(output.rglob("*")) if path.is_file() and path.name != "PUBLIC-FILES.json"]
    atom(output / "PUBLIC-FILES.json", json.dumps({"scope": "all final files except this inventory itself", "files": files}, indent=2) + "\n")
    with tarfile.open(a.archive, "w:gz") as stream:
        for path in sorted(output.rglob("*")):
            if path.is_file():
                stream.add(path, arcname=str(path.relative_to(output)), recursive=False)
    all_files = [path for path in output.rglob("*") if path.is_file()]
    receipt.update(output=str(output), archive=str(a.archive), archive_sha256=digest(a.archive),
                   archive_bytes=a.archive.stat().st_size, files=len(all_files),
                   bytes=sum(path.stat().st_size for path in all_files), html_pages=sum(path.suffix == ".html" for path in all_files))
    atom(a.receipt, json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "output", "archive", "archive_sha256", "archive_bytes", "files", "bytes", "html_pages")}))


if __name__ == "__main__":
    main()
