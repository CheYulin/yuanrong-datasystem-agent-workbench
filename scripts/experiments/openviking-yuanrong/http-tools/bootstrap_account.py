#!/usr/bin/env python3
"""Create one isolated E2E account using a lab root key; store generated key privately."""
import argparse,json,os,urllib.request
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--base-url',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--account',default='ovyr_http_lab');p.add_argument('--root-key-file',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True);keyfile=a.output/'user.key';assert not keyfile.exists(),'Refuse to overwrite a provisioned key'
request=urllib.request.Request(a.base_url+'/api/v1/admin/accounts',data=json.dumps({'account_id':a.account,'admin_user_id':'labadmin'}).encode(),headers={'Content-Type':'application/json','X-API-Key':a.root_key_file.read_text().strip() if a.root_key_file else os.environ['OV_LAB_ROOT_KEY']},method='POST')
with urllib.request.urlopen(request,timeout=120)as response:data=json.loads(response.read())
assert data['status']=='ok',data;key=data['result'].pop('user_key');fd=os.open(keyfile,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w')as f:f.write(key)
data['result']['user_key_present']=True;data['scope']='isolated lab account; generated key excluded from shareable evidence';(a.output/'account-provisioning.json').write_text(json.dumps(data,indent=2));print(json.dumps({'account':a.account,'provisioned':True,'key_stored_privately':True}))
