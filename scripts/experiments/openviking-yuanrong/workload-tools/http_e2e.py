#!/usr/bin/env python3
"""Exercise real running OpenViking HTTP filesystem routes; never substitutes storage.
Requires a separately started service with the desired real RAGFS/Provider configuration.
This is a filesystem-route E2E check, not a claim about semantic retrieval quality.
"""
import argparse
import datetime
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base-url',required=True)
    p.add_argument('--uri-parent',required=True,help='Existing authorized parent, e.g. viking://resources')
    p.add_argument('--api-key-env',default='OV_LAB_API_KEY')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--source-head',required=True)
    p.add_argument('--model-mode',choices=['external','deterministic_fixture','not_exercised'],required=True)
    p.add_argument('--timeout',type=float,default=180)
    args=p.parse_args();output=args.output.resolve()
    if output.exists():p.error('output must be a fresh directory')
    if not args.uri_parent.startswith('viking://'):p.error('uri-parent must be a viking URI')
    output.mkdir(parents=True)
    root=args.uri_parent.rstrip('/')+'/ovyr-http-'+uuid.uuid4().hex
    key=os.environ.get(args.api_key_env)
    headers={'Content-Type':'application/json'}
    if key:headers['X-API-Key']=key
    rows=[];status={'schema_version':1,'status':'running','source_head':args.source_head,
        'uri_root':root,'model_mode':args.model_mode,'api_key_present':bool(key),
        'scope':'real HTTP filesystem routes -> OpenViking service -> RAGFS -> configured cache provider; semantic quality is not tested'}
    (output/'status.json').write_text(json.dumps(status,indent=2)+'\n')
    def call(name,method,path,params=None,body=None,expected_status=200):
        url=args.base_url.rstrip('/')+path
        if params:url+='?'+urllib.parse.urlencode({k:str(v).lower()if isinstance(v,bool)else v for k,v in params.items()})
        request=urllib.request.Request(url,data=json.dumps(body).encode()if body is not None else None,headers=headers,method=method)
        row={'step':name,'method':method,'path':path,'params':params,'request_body':body,
            'start_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'start_monotonic_ns':time.monotonic_ns()}
        started=time.perf_counter_ns()
        try:
            try:
                with urllib.request.urlopen(request,timeout=args.timeout)as response:
                    code=response.status;raw=response.read()
            except urllib.error.HTTPError as error:
                code=error.code;raw=error.read()
            row.update(duration_ns=time.perf_counter_ns()-started,http_status=code)
            payload=json.loads(raw)
            row['response']=payload
            if code!=expected_status:raise AssertionError(f'{name}: HTTP {code}, expected {expected_status}: {payload}')
            if code==200 and isinstance(payload,dict)and payload.get('status')not in {None,'ok','healthy','ready'}:
                raise AssertionError(f'{name}: unsuccessful response {payload}')
            row['status']='passed'
            return payload.get('result',payload)if isinstance(payload,dict)else payload
        except Exception as error:
            row.update(status='failed',error_type=type(error).__name__,error=str(error))
            raise
        finally:
            row['end_monotonic_ns']=time.monotonic_ns();rows.append(row)
            with(output/'http-operations.jsonl').open('a',encoding='utf-8')as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    text='OVLAB_HTTP_NEEDLE original content\n';changed='OVLAB_HTTP_NEEDLE updated content\n'
    file=root+'/document.txt';moved=root+'/renamed.txt'
    try:
        call('ready','GET','/ready')
        call('owned-root-must-not-exist','GET','/api/v1/fs/stat',{'uri':root},expected_status=404)
        call('mkdir','POST','/api/v1/fs/mkdir',body={'uri':root})
        call('write','POST','/api/v1/content/write',body={'uri':file,'content':text,'mode':'create','wait':False,'processing_mode':'vectors_only'})
        assert call('read','GET','/api/v1/content/read',{'uri':file,'raw':True})==text
        for phase in ['first','warm']:
            listing=call('tree-'+phase,'GET','/api/v1/fs/tree',{'uri':root,'output':'original','include_abstract':False,'include_overview':False,'level_limit':10})
            assert 'document.txt'in json.dumps(listing)
            glob=call('glob-'+phase,'POST','/api/v1/search/glob',body={'uri':root,'pattern':'*.txt','node_limit':1000})
            assert 'document.txt'in json.dumps(glob)
            grep=call('grep-'+phase,'POST','/api/v1/search/grep',body={'uri':root,'pattern':'OVLAB_HTTP_NEEDLE','node_limit':1000})
            assert 'original content'in json.dumps(grep)
        call('replace','POST','/api/v1/content/write',body={'uri':file,'content':changed,'mode':'replace','wait':False,'processing_mode':'vectors_only'})
        assert call('read-after-replace','GET','/api/v1/content/read',{'uri':file,'raw':True})==changed
        grep=call('grep-after-replace','POST','/api/v1/search/grep',body={'uri':root,'pattern':'OVLAB_HTTP_NEEDLE','node_limit':1000})
        assert 'updated content'in json.dumps(grep)and'original content'not in json.dumps(grep)
        call('rename','POST','/api/v1/fs/mv',body={'from_uri':file,'to_uri':moved})
        call('old-path-absent','GET','/api/v1/content/read',{'uri':file,'raw':True},expected_status=404)
        assert call('new-path-read','GET','/api/v1/content/read',{'uri':moved,'raw':True})==changed
        call('delete-owned-file','DELETE','/api/v1/fs',{'uri':moved,'wait':False})
        call('deleted-path-absent','GET','/api/v1/content/read',{'uri':moved,'raw':True},expected_status=404)
        status['status']='passed'
        return 0
    except Exception as error:
        status.update(status='failed',error_type=type(error).__name__,error=str(error))
        return 1
    finally:
        status.update(requests=len(rows),failed_requests=sum(x['status']!='passed'for x in rows),
            finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            model_limit='vectors_only still needs a real or explicitly labelled fixture embedder for indexed namespaces; no model substitutes are installed by this driver',
            cache_limit='Pair route success with per-run provider audit/SDK logs; correct backend fallback alone is insufficient')
        (output/'status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'status':status['status'],'output':str(output),'requests':len(rows)}))

if __name__=='__main__':raise SystemExit(main())
