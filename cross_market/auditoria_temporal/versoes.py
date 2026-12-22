"""Estado exacto depois de cada execução: jogos em aberto, hora marcada nesse momento e, desde a PR #248, linhas retiradas."""
import json,re,subprocess,zipfile,glob,time,gzip,os,datetime as dt
R='/home/claude/goal-roi'
def git(*a,inp=None): return subprocess.run(['git','-C',R,*a],capture_output=True,input=inp)
fl={o['id']:o for o in json.load(open('/home/claude/w/fotos_log.json')) if o['n'] is not None}; J=[]
for i,o in fl.items():
    z=zipfile.ZipFile('/home/claude/logs/%d.zip'%i); t='\n'.join(z.read(n).decode('utf-8','replace') for n in z.namelist() if n.endswith('.txt') and '/' not in n)
    m=re.findall(r'^\S+ publicado pinnapi-dados ([0-9a-f]{40})',t,re.M) or re.findall(r'\.\.\.\S+ ([0-9a-f]{40}) -> pinnapi-dados',t); J.append((o['log'],i,m[0] if m else None))
J.sort(); act=[(x['timestamp'],x['after']) for x in json.load(open('/home/claude/w/act_pinnapi-dados.json'))]; act.sort()
p=lambda s:dt.datetime.fromisoformat(re.sub(r'(\.\d{6})\d*','\\1',s).replace('Z','+00:00'))
A=[(p(a),b) for a,b in act]; K=[]
for k,(l,i,s) in enumerate(J):
    if not s:   # antes de 15/12 o registo não imprime o commit: a 1.ª publicação depois do registo e antes do registo seguinte
        a=p(l); b=p(J[k+1][0]) if k+1<len(J) else a+dt.timedelta(minutes=20); c=[y for x,y in A if a<=x<b]; s=c[0] if c else None
    K.append((l,i,s))
print('execuções',len(K),'com commit',sum(bool(x[2]) for x in K),flush=True)
out={}; t0=time.time(); S=[x for x in K if x[2]]
for b in range(0,len(S),40):
    B=S[b:b+40]; sh=[x[2] for x in B]; git('fetch','-q','--filter=blob:none','--depth','1','origin',*sh)
    oid=[git('rev-parse',s+':pinnapi_estado.json').stdout.decode().strip() for s in sh]
    git('fetch','-q','--no-tags','--no-write-fetch-head','--filter=blob:none','--stdin','origin',inp='\n'.join(oid).encode())
    for (l,i,s) in B:
        r=git('show',s+':pinnapi_estado.json')
        if r.returncode or not r.stdout: out[l]=None; continue
        e=json.loads(r.stdout)['events']; out[l]={'sha':s,'ev':{k:v['starts'] for k,v in e.items()},'seen':{k:[v.get('last_seen'),v.get('gone')] for k,v in e.items() if 'last_seen' in v}}
    print(b+len(B),'/',len(S),'%.0fs'%(time.time()-t0),flush=True)
json.dump(out,gzip.open('/home/claude/w/versoes.json.gz','wt')); print('falhas',sum(v is None for v in out.values()))
