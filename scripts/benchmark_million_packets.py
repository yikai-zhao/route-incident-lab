"""Measured loopback UDP campaign. Sent and delivered totals stay separate."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import time

def trial(index, args):
    mode=('scalar','batch')[index%2]
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    timeout=min(60000,int(args.count/args.rate*1000*2)+args.grace_ms)
    cmd=[str(args.receiver.resolve()),'-',str(port),str(args.count),str(timeout),'65536','0','-',f'--rx={mode}','--sink=none','--idle=spin']
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        time.sleep(.2)
        tx=subprocess.run([str(args.publisher.resolve()),str(port),str(args.count),str(args.rate),"7",str(args.burst)],capture_output=True,text=True,timeout=60)
        rx,err=proc.communicate(timeout=65)
        record=dict(index=index,mode=mode,tx_exit=tx.returncode,rx_exit=proc.returncode,tx=json.loads(tx.stdout),rx=json.loads(rx),stderr=err,tx_stderr=tx.stderr)
        (args.out/f'trial-{index:02}.json').write_text(json.dumps(record,indent=2)+'\n')
        return record
    finally:
        if proc.poll() is None: proc.kill();proc.communicate()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--receiver',type=Path,required=True);p.add_argument('--publisher',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--count',type=int,default=1000000);p.add_argument('--rate',type=int,default=100000);p.add_argument('--trials',type=int,default=10);p.add_argument('--parallel',type=int,default=1);p.add_argument('--burst',type=int,default=16);p.add_argument('--grace-ms',type=int,default=1000)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.parallel) as ex: rows=list(ex.map(lambda i:trial(i,a),range(a.trials)))
    summary=dict(attempted=sum(x['tx']['attempted'] for x in rows),successful_sendto=sum(x['tx']['successful_sendto'] for x in rows),received_datagrams=sum(x['rx']['received_datagrams'] for x in rows),processed=sum(x['rx']['processed'] for x in rows),application_queue_drops=sum(x['rx']['application_queue_drops'] for x in rows),trials=rows,scope='Linux loopback, no NIC or FRR',rate_pps=a.rate,parallel=a.parallel,burst=a.burst,binary_sha256={str(p.name):hashlib.sha256(p.read_bytes()).hexdigest() for p in (a.receiver,a.publisher)})
    (a.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({k:v for k,v in summary.items() if k!='trials'},indent=2))
if __name__=='__main__':main()
