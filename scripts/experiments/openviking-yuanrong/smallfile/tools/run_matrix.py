#!/usr/bin/env python3
"""Execute one declared, bounded cache comparison on task-owned service units."""
import argparse
import datetime
import itertools
import json
import random
import re
import subprocess
import sys
import time
from pathlib import Path

VARIANTS=('redis','yr-local','dragonfly','yr-meta','valkey')
RESP_PORT={'redis':33851,'valkey':33852,'dragonfly':33853}

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def write(path,value):
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n')

def execute(argv,base,name):
    with (base/(name+'.stdout')).open('x') as out,(base/(name+'.stderr')).open('x') as err:
        result=subprocess.run(argv,stdout=out,stderr=err,check=False)
    if result.returncode:
        tail=(base/(name+'.stderr')).read_text(errors='replace')[-2000:]
        raise RuntimeError(f'{name} exited {result.returncode}: {tail}')

def variants_order(variants,repeat,seed):
    order=list(variants)
    random.Random(seed).shuffle(order)
    offset=(repeat-1)*2%len(order)
    order=order[offset:]+order[:offset]
    if repeat%2==0:order.reverse()
    return order

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--tag',required=True)
    parser.add_argument('--variants',nargs='+',choices=VARIANTS,default=VARIANTS)
    parser.add_argument('--sizes',type=int,nargs='+',default=[1024,4096,65536,262144])
    parser.add_argument('--threads',type=int,nargs='+',default=[1,8,32])
    parser.add_argument('--ops',nargs='+',choices=['get','set'],default=['get','set'])
    parser.add_argument('--repeats',type=int,default=3)
    parser.add_argument('--keys',type=int,default=1024)
    parser.add_argument('--seconds',type=float,default=5)
    parser.add_argument('--warmup',type=float,default=1)
    parser.add_argument('--seed',type=int,default=61107)
    parser.add_argument('--dragonfly-io',choices=['uring','epoll'],required=True)
    parser.add_argument('--sdk-root',type=Path,default=Path('/path/to/datasystem'))
    args=parser.parse_args()
    if not re.fullmatch('[a-z0-9]{2,10}',args.tag):parser.error('Use 2–10 lowercase ASCII tag characters')
    if len(set(args.variants))!=len(args.variants) or len(set(args.sizes))!=len(args.sizes) or len(set(args.threads))!=len(args.threads) or len(set(args.ops))!=len(args.ops):parser.error('Duplicate matrix axes')
    if not 1<=args.repeats<=5 or not 0<args.seconds<=15 or any(not 32<=v<=1048576 for v in args.sizes) or any(not 1<=n<=64 for n in args.threads):parser.error('Out-of-range matrix axis')
    if not args.keys>=max(args.threads) or args.keys*max(args.sizes)>1073741824:parser.error('Bound the total working set to 1 GiB and assign at least one key per thread')
    root=args.root.resolve()
    target=root/'matrix'/args.tag
    target.mkdir(parents=True,exist_ok=False)
    plan=[]
    for repeat in range(1,args.repeats+1):
        cases=list(itertools.product(args.sizes,args.threads,args.ops))
        random.Random(args.seed+repeat).shuffle(cases)
        for variant in variants_order(args.variants,repeat,args.seed):
            run_id=f'{args.tag}-r{repeat}-{variant}'
            plan.append({'id':run_id,'variant':variant,'repeat':repeat,'cases':[{'id':f'{run_id}-s{s}-c{c}-{op}','size':s,'threads':c,'op':op}for s,c,op in cases]})
    metadata={k:str(v)if isinstance(v,Path)else v for k,v in vars(args).items()}
    write(target/'plan.json',{'schema':1,'start_utc':now(),'arguments':metadata,'blocks':plan,'transport':'native deployment, RESP loopback TCP vs DS native SHM/TCP; not transport-equivalent','expected_cases':sum(len(block['cases'])for block in plan)})
    completed=[]
    start=time.monotonic()
    def progress(kind,**fields):
        row={'time_utc':now(),'event':kind,**fields}
        with(target/'progress.ndjson').open('a')as out:out.write(json.dumps(row)+'\n')
        print(json.dumps(row),flush=True)
    try:
        for block in plan:
            block_dir=target/block['id'];block_dir.mkdir()
            run_id,variant=block['id'],block['variant']
            yr=variant.startswith('yr-')
            if yr:
                manage=[sys.executable,str(root/'deployment-tools/lifecycle.py')]
                common=['--task-root',str(root),'--source-root',str(args.sdk_root),'--run-id',run_id]
                start_server=manage+['start',*common]
                stop_server=manage+['stop',*common]
                status_server=manage+['status',*common]
                backend='yr';mode=variant.split('-')[1];port=33831
                service_units=[f'ovsf-{run_id}-{suffix}.service'for suffix in ['w0','w1','c']]
            else:
                manage=[sys.executable,str(root/'competitor-tools/lifecycle.py'),'--root',str(root)]
                start_server=manage+['start','--run-id',run_id,'--backend',variant]
                if variant=='dragonfly':start_server+=['--io-backend',args.dragonfly_io]
                stop_server=manage+['stop','--run-id',run_id]
                status_server=manage+['status','--run-id',run_id]
                backend=variant;mode='local';port=RESP_PORT[variant]
                service_units=[f'ovsf-resp-{run_id}.service']
            progress('block_start',block=run_id,variant=variant)
            execute(start_server,block_dir,'start')
            try:
                for case in block['cases']:
                    argv=[sys.executable,str(root/'tools/run_case.py'),'--root',str(root),'--sdk-root',str(args.sdk_root),'--case-id',case['id'],'--backend',backend,'--mode',mode,'--port',str(port),'--threads',str(case['threads']),'--size',str(case['size']),'--keys',str(args.keys),'--op',case['op'],'--seconds',str(args.seconds),'--warmup',str(args.warmup),'--monitor']
                    if yr:argv+=['--alternate-port','33832']
                    for unit in service_units:argv+=['--server-unit',unit]
                    execute(argv,block_dir,case['id'])
                    summary=json.loads((root/'cases'/case['id']/'summary.json').read_text())
                    completed.append(case['id'])
                    progress('case_passed',case=case['id'],success=summary['success'],p99_us=summary['latency_us']['p99'],ops_per_second=summary['success_ops_per_second'])
                execute(status_server,block_dir,'status-final')
            finally:
                execute(stop_server,block_dir,'stop')
            progress('block_stopped',block=run_id)
        write(target/'completed.json',{'status':'passed','cases':completed,'seconds':time.monotonic()-start,'end_utc':now()})
    except BaseException as error:
        write(target/'completed.json',{'status':'failed','cases':completed,'error':str(error),'seconds':time.monotonic()-start,'end_utc':now()})
        raise

if __name__=='__main__':main()
