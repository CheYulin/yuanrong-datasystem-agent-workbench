#!/usr/bin/env python3
"""Run the HTTP route driver with a private key passed only via child environment."""
import argparse,json,os,subprocess,sys
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--run-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();deployment=json.loads((a.run_root/'deployment.json').read_text());env=dict(os.environ,OV_LAB_API_KEY=(a.run_root/'credentials/user.key').read_text().strip());argv=[sys.executable,str(Path(__file__).with_name('http_e2e.py')),'--base-url',deployment['base_url'],'--uri-parent','viking://resources','--output',str(a.output),'--source-head',deployment['source_sha'],'--model-mode','deterministic_fixture'];raise SystemExit(subprocess.run(argv,env=env).returncode)
