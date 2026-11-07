#!/usr/bin/env python3
"""Real HTTP upload -> parse/semantic/vector indexing -> retrieval, using models-only fixture."""
import argparse,json,os,time,urllib.request,uuid
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--base-url',required=True);p.add_argument('--key-file',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);key=a.key_file.read_text().strip();root='viking://resources/ovyr-semantic-'+uuid.uuid4().hex;rows=[]
def call(name,path,body,content_type='application/json'):
 payload=json.dumps(body).encode()if isinstance(body,dict)else body;request=urllib.request.Request(a.base_url+path,data=payload,headers={'Content-Type':content_type,'X-API-Key':key},method='POST');start=time.time_ns()
 try:
  with urllib.request.urlopen(request,timeout=240)as r:data=json.loads(r.read());code=r.status
  assert code==200 and data.get('status')=='ok',data
  row={'step':name,'path':path,'http_status':code,'response':data,'status':'passed','start_wall_ns':start,'duration_ns':time.time_ns()-start};rows.append(row);return data['result']
 finally:
  if rows:(a.output/'operations.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
status={'status':'running','model_mode':'deterministic_fixture','quality_claim':False,'root':root,'scope':'Actual OV HTTP resource ingestion, markdown parser, semantic processing, embedding/index and find; only external model API is deterministic fixture'}
try:
 boundary='ovyr'+uuid.uuid4().hex;text='# OpenViking Yuanrong laboratory\n\nOVYR_SEMANTIC_NEEDLE cache plugin verification.\nThe laboratory workflow stores file content and retrieves indexed resources.\n';multipart=(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="ovyr-lab.md"\r\nContent-Type: text/markdown\r\n\r\n'+text+f'\r\n--{boundary}--\r\n').encode()
 upload=call('temp-upload','/api/v1/resources/temp_upload',multipart,'multipart/form-data; boundary='+boundary);assert upload['temp_file_id']
 ingest=call('ingest-wait-semantic-and-vectors','/api/v1/resources',{'temp_file_id':upload['temp_file_id'],'to':root,'wait':True,'processing_mode':'semantic_and_vectors','reason':'Source-built OV + real Yuanrong plugin E2E; deterministic model fixture only'})
 status['ingest']=ingest;target=ingest.get('root_uri')or root;status['target']=target
 result=call('semantic-find','/api/v1/search/find',{'query':'OVYR_SEMANTIC_NEEDLE cache plugin verification','target_uri':target,'limit':10,'read_content':True})
 status['find']=result;resources=result.get('resources',[])if isinstance(result,dict)else[];assert resources,'Find must return at least one actual indexed resource';assert any(target in json.dumps(item)for item in resources),'Retrieved resource must belong to this upload target'
 status.update(status='passed',retrieved_resources=len(resources),requests=len(rows))
except Exception as error:status.update(status='failed',error_type=type(error).__name__,error=str(error),requests=len(rows));raise
finally:(a.output/'status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2));print(json.dumps({'status':status['status'],'requests':len(rows),'output':str(a.output)}))
