"""Independent local TCP listener episodes, not routing protocol evidence."""
import argparse,concurrent.futures,hashlib,json,random,subprocess
from pathlib import Path

def run_one(binary,out,index,mode,count,concurrency,timeout):
    raw=out/f'{index:05}.tsv'
    p=subprocess.run([str(binary.resolve()),str(count),str(concurrency),mode,str(timeout),str(raw)],capture_output=True,text=True,timeout=300)
    if p.returncode:
        (out/f'{index:05}.failed.json').write_text(json.dumps(dict(mode=mode,exit=p.returncode,stdout=p.stdout,stderr=p.stderr))+'\n')
        raise RuntimeError(p.stderr)
    r=json.loads(p.stdout)
    if r['attempts']!=count or r['completed']!=count or r['application_acks']+sum(r['errors'].values())!=count:raise ValueError('counter mismatch')
    r['raw_sha256']=hashlib.sha256(raw.read_bytes()).hexdigest();r['raw_file']=raw.name
    (out/f'{index:05}.json').write_text(json.dumps(r,indent=2)+'\n')
    return r

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--binary',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--parallel',type=int,default=4);p.add_argument('--scale',action='store_true');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    if a.scale:jobs=[('healthy',2500000,256,1000)]*4
    else:
        modes=['refused']*500+['backlog']*500+['healthy']*250;random.Random(20261221).shuffle(modes)
        jobs=[(m,64,32,50 if m=='backlog' else 1000) for m in modes]
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.parallel) as ex:rows=list(ex.map(lambda x:run_one(a.binary,a.out,x[0],*x[1]),enumerate(jobs)))
    def classify(r):
        if r['application_acks']==r['attempts']:return 'healthy'
        if r['errors'].get('111',0)==r['attempts']:return 'refused'
        if r['errors'].get('110',0)==r['attempts']:return 'backlog'
        return 'ambiguous'
    predictions=[dict(case=i,label=r['mode'],prediction=classify(r),attempts=r['attempts'],errors=r['errors'],handshakes=r['handshakes']) for i,r in enumerate(rows)]
    report=dict(scope='localhost TCP with one-byte application acknowledgment; abortive client close; fresh independent listener cases, not route failures or FRR',attempts=sum(r['attempts'] for r in rows),handshakes=sum(r['handshakes'] for r in rows),application_acks=sum(r['application_acks'] for r in rows),server_greetings=sum(r['server_greetings'] for r in rows),episodes=len(rows),correct=sum(x['label']==x['prediction'] for x in predictions),fault_episodes=sum(x['label']!='healthy' for x in predictions),control_episodes=sum(x['label']=='healthy' for x in predictions),fault_correct=sum(x['label']!='healthy' and x['label']==x['prediction'] for x in predictions),false_alarms=sum(x['label']=='healthy' and x['prediction']!='healthy' for x in predictions),predictions=predictions,trials=rows if a.scale else None)
    (a.out/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('predictions','trials')},indent=2))
if __name__=='__main__':main()
