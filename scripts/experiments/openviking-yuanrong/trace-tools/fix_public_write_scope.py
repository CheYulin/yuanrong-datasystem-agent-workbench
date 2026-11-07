#!/usr/bin/env python3
"""Preserve all write models while correcting empty bands and missing Worker identity."""
import argparse
import json
import os
from pathlib import Path
import shutil
import tarfile
from fix_public_empty_read import digest, atom, block_hash


def transform(text):
    def replace(old, new):
        nonlocal text
        assert text.count(old) == 1, "Unexpected write renderer: " + old[:90]
        text = text.replace(old, new, 1)
    replace("const stages = [...new Set(filtered.map(row=>row.write_primary_stage))].sort();",
            "const stages = [...new Set(grouped.flat().map(row=>row.write_primary_stage))].sort();")
    replace("series:stages.map((stage,index)=>", "graphic:covered?[]:[{type:'text',left:'center',top:'middle',style:{text:'当前五档内无写入 Trace；低于5ms或时延未观测另计。无样本不表示0ms。',fill:'#667085',font:'12px Microsoft YaHei'}}],\n          series:stages.map((stage,index)=>")
    replace("].filter((h) => !pick || h === pick),", "].filter((h) => Boolean(h) && (!pick || h === pick)),")
    replace('table("worker-table", rs, [', 'if(!hosts.length)chart("worker-chart",{series:[],graphic:[{type:"text",left:"center",top:"middle",style:{text:"当前写入范围未观测到可识别 Worker 节点；不以空身份构造节点",fill:"#667085",font:"12px Microsoft YaHei"}}]});\n        table("worker-table", rs, [')
    replace('text: "图 5-2 " + (pick || "全部Worker") + " · 本地1秒桶",',
            'text: "图 5-2 " + (pick || "当前日志记录（可含身份未观测）") + " · 本地1秒桶",')
    replace("Worker ${new Set(events.map(e=>e.host)).size} 个", "已识别 Worker ${new Set(events.map(e=>e.host).filter(Boolean)).size} 个；身份未观测 ${events.filter(e=>!e.host).length} 条")
    return text


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("source","source-archive","output","archive","receipt"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();source,output=a.source.resolve(),a.output.resolve()
    assert source.is_dir()and a.source_archive.is_file()
    assert not output.exists()and not a.archive.exists()and not a.receipt.exists()
    assert not output.is_relative_to(source)and not source.is_relative_to(output)
    assert all(not path.is_symlink()for path in source.rglob("*"))
    shutil.copytree(source,output,copy_function=os.link);proofs=[]
    for path in sorted(source.glob("runs/*/bottleneck.write.html")):
        before=path.read_text();after=transform(before)
        pieces={"MODEL":("const MODEL =",",\n        ALL = MODEL.rows"),
                "registry_engine_and_contract":("window.REPORT_COMPONENT_REGISTRY","</script>")}
        hashes={name:block_hash(before,*limits)for name,limits in pieces.items()}
        assert all(block_hash(after,*pieces[name])==value for name,value in hashes.items())
        target=output/path.relative_to(source);atom(target,after)
        proofs.append({"file":str(path.relative_to(source)),"before_sha256":digest(path),"after_sha256":digest(target),"unchanged_model_blocks":hashes})
    assert len(proofs)==6
    changed=[str(path.relative_to(source))for path in sorted(source.rglob("*"))if path.is_file()and digest(path)!=digest(output/path.relative_to(source))]
    assert changed==[item["file"]for item in proofs]
    receipt={"status":"display_generation_created_browser_pending","source_archive_sha256":digest(a.source_archive),
             "patch_scope":"Write bands derive plotted stages only from eligible band samples; missing Worker identity creates no node; observed timestamped access records retained",
             "model_bytes_changed":False,"registry_engine_and_contract_changed":False,"changed_source_files":changed,"proofs":proofs}
    atom(output/"WRITE-SCOPE-PRESENTATION.json",json.dumps(receipt,ensure_ascii=False,indent=2)+"\n")
    files=[{"path":str(path.relative_to(output)),"bytes":path.stat().st_size,"sha256":digest(path)}for path in sorted(output.rglob("*"))if path.is_file()and path.name!="PUBLIC-FILES.json"]
    atom(output/"PUBLIC-FILES.json",json.dumps({"scope":"all final files except this inventory itself","files":files},indent=2)+"\n")
    with tarfile.open(a.archive,"w:gz")as stream:
        for path in sorted(output.rglob("*")):
            if path.is_file():stream.add(path,arcname=str(path.relative_to(output)),recursive=False)
    items=[path for path in output.rglob("*")if path.is_file()]
    receipt.update(output=str(output),archive=str(a.archive),archive_sha256=digest(a.archive),archive_bytes=a.archive.stat().st_size,
                   files=len(items),bytes=sum(path.stat().st_size for path in items),html_pages=sum(path.suffix==".html"for path in items))
    atom(a.receipt,json.dumps(receipt,ensure_ascii=False,indent=2)+"\n");print(json.dumps({key:receipt[key]for key in("status","output","archive_sha256","archive_bytes","files","bytes","html_pages")}))


if __name__=="__main__":main()
