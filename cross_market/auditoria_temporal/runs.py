import json,subprocess,re
def api(u,o='/tmp/r.json'):
    r=subprocess.run(['curl','-sS','-L','-w','%{http_code}','-o',o,u],capture_output=True,text=True); return r.stdout,r.stderr[-200:]
B='https://api.github.com/repos/nunovinhas-creator/goal-roi/actions/'
runs=[]
for d in range(8,23):
    p=1
    while True:
        s,e=api(B+'workflows/pinnapi-live.yml/runs?per_page=100&page=%d&created=2026-12-%02d'%(p,d)); j=json.load(open('/tmp/r.json'))
        if 'workflow_runs' not in j: print(s,e,str(j)[:300]); break
        w=j['workflow_runs']; runs+=[{k:x[k] for k in('id','created_at','run_started_at','updated_at','status','conclusion','event','head_sha','run_attempt')} for x in w]
        if len(w)<100: break
        p+=1
json.dump(runs,open('/home/claude/w/runs.json','w')); import collections
print(len(runs),collections.Counter(r['conclusion'] for r in runs),collections.Counter(r['created_at'][:10] for r in runs))
i=[r for r in runs if r['conclusion']=='success'][5]['id']; print(api(B+'runs/%d/logs'%i,'/tmp/log.zip')); subprocess.run('file /tmp/log.zip; head -c 300 /tmp/log.zip; unzip -l /tmp/log.zip | head -20',shell=True)
