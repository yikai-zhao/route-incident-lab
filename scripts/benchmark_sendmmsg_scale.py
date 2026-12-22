"""Actual local packet campaign: reports every attempted/received/processed count."""
import argparse,concurrent.futures,hashlib,json,socket,subprocess,time
from pathlib import Path

def trial(i,a):
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    timeout=min(60000,int(a.count/a.rate*1000*1.6)+2000)
    cmd=[str(a.receiver.resolve()),'-',str(port),str(a.count),str(timeout),'65536','0','-','--rx=batch','--sink=none','--idle=spin',f'--rx-batch-size={a.batch}']
    rx=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        time.sleep(.2)
        tx=subprocess.run([str(a.sender.resolve()),str(port),str(a.count),str(a.rate),str(a.batch)],capture_output=True,text=True,timeout=90)
        r,err=rx.communicate(timeout=65)
        item=dict(trial=i,tx_exit=tx.returncode,rx_exit=rx.returncode,tx=json.loads(tx.stdout),rx=json.loads(r),tx_stderr=tx.stderr,rx_stderr=err)
        (a.out/f'trial-{i:03}.json').write_text(json.dumps(item,indent=2)+'\n')
        return item
    finally:
        if rx.poll() is None:rx.kill();rx.communicate()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--receiver',type=Path,required=True);p.add_argument('--sender',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--count',type=int,default=1000000);p.add_argument('--rate',type=int,default=300000);p.add_argument('--batch',type=int,default=64);p.add_argument('--trials',type=int,default=2);p.add_argument('--parallel',type=int,default=1);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.parallel) as ex:rows=list(ex.map(lambda i:trial(i,a),range(a.trials)))
    report={'scope':'real loopback; no network routing or NIC','attempted':sum(x['tx']['attempted'] for x in rows),'sent':sum(x['tx']['successful_datagrams'] for x in rows),'received':sum(x['rx']['received_datagrams'] for x in rows),'processed':sum(x['rx']['processed'] for x in rows),'application_drops':sum(x['rx']['application_queue_drops'] for x in rows),'complete_trials':sum(x['rx']['complete'] for x in rows),'rate':a.rate,'batch':a.batch,'parallel':a.parallel,'trials':rows}
    (a.out/'summary.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='trials'},indent=2))
if __name__=='__main__':main()
