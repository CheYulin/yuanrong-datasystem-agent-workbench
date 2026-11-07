#!/usr/bin/env python3
"""Deterministic OpenAI-compatible MODELS-ONLY fixture. No storage/retrieval implementation."""
import argparse,hashlib,json,math,re,time,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=32842);p.add_argument('--audit',type=Path,required=True);a=p.parse_args();a.audit.parent.mkdir(parents=True,exist_ok=True);lock=threading.Lock()
def embed(text,n):
 v=[0.0]*n
 for token in re.findall(r'\w+',str(text).lower())or['empty']:
  h=hashlib.sha256(token.encode()).digest();v[int.from_bytes(h[:4],'little')%n]+=1.0 if h[4]&1 else -1.0
 norm=math.sqrt(sum(x*x for x in v))or 1;return[x/norm for x in v]
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def reply(self,body,status=200):
  data=json.dumps(body).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self):self.reply({'fixture':'deterministic_models_only','ready':True})
 def do_POST(self):
  start=time.time_ns();data=json.loads(self.rfile.read(int(self.headers.get('Content-Length',0))))
  if self.path.rstrip('/').endswith('/embeddings'):
   inputs=data.get('input','');inputs=inputs if isinstance(inputs,list)else[inputs];n=int(data.get('dimensions')or 32);answer={'object':'list','model':data.get('model'),'data':[{'object':'embedding','index':i,'embedding':embed(x,n)}for i,x in enumerate(inputs)],'usage':{'prompt_tokens':sum(len(str(x).split())for x in inputs),'total_tokens':sum(len(str(x).split())for x in inputs)}}
  elif self.path.rstrip('/').endswith('/chat/completions'):
   text='Laboratory fixture summary. This deterministic response verifies model API wiring only; it has no model-quality claim.'
   answer={'id':'chatcmpl-fixture-'+str(start),'object':'chat.completion','created':int(time.time()),'model':data.get('model'),'choices':[{'index':0,'message':{'role':'assistant','content':text},'finish_reason':'stop'}],'usage':{'prompt_tokens':1,'completion_tokens':20,'total_tokens':21}}
  else:self.reply({'error':{'message':'Unsupported fixture path','type':'fixture_error'}},404);return
  with lock:
   with a.audit.open('a')as f:f.write(json.dumps({'wall_ns':start,'path':self.path,'model':data.get('model'),'input_count':len(data.get('input',[]))if isinstance(data.get('input'),list)else 1,'duration_ns':time.time_ns()-start,'fixture':'models_only','dimensions':data.get('dimensions')})+'\n')
  self.reply(answer)
ThreadingHTTPServer(('127.0.0.1',a.port),Handler).serve_forever()
