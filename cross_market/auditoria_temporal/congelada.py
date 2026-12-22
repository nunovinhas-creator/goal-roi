"""Fotografias sem nenhuma mudança: noite calma, ou a fonte devolveu preços parados?"""
import json,gzip,re,bisect,collections,datetime as dt,numpy as np
src=open('/home/claude/w/auditoria.py').read().split('st=C(); vistos')[0]; exec(src)
f=lambda t:dt.datetime.fromtimestamp(t,dt.timezone.utc).strftime('%d/%m %H:%M')
R=[r for r in runs if r['ev']]; 
for r in R:
    r['U']=[i for i,s in r['ev'].items() if s>r['ts']]; r['falta']=len(r['U'])-r['n']; r['mud']=sum(r['ts'] in mudt.get(i,()) for i in r['U']); r['prox']=sum(r['ev'][i]-r['ts']<7200 for i in r['U'])
# sequências sem mudanças
seq=[];c=[]
for r in R:
    if r['mud']==0: c.append(r)
    else:
        if c: seq.append(c)
        c=[]
print('sequências sem mudanças:'); 
for s in seq: print('  ',f(s[0]['ts']),'→',f(s[-1]['ts']),'execuções',len(s),'jogos na foto',s[0]['n'],'a menos de 2 h do início',max(r['prox'] for r in s),'faltam',[r['falta'] for r in s][:4])
tx=[r['mud']/len(r['U']) for r in R if r['mud'] and len(r['U'])>=20]; print('nas restantes, %% dos jogos que mudam por foto: p1 %.1f p10 %.1f mediana %.1f'%tuple(100*x for x in np.quantile(tx,[.01,.1,.5])))
# comparação com a OddsPapi: nos jogos cujo momento -2 h / -6 h caiu num período parado, os preços coincidem menos?
A=G; B=json.load(open('/home/claude/d/pinnacle-dados/pinnacle_estado.json'))['games']; X=json.load(open('/home/claude/w/pares.json'))
lon=[(s[0]['ts']-1200,s[-1]['ts']) for s in seq if len(s)>=3]; print('períodos com ≥3 fotografias paradas:',[(f(a),f(b)) for a,b in lon])
d=collections.defaultdict(list)
for a,b in X:
    ko=T0(A[a]['kickoff'])
    for n,h in(('p6',6),('p2',2)):
        t=ko-h*3600
        if A[a]['coverage_h']<h+1: continue
        z='parado' if any(x<=t<=y for x,y in lon) else 'normal'
        for k,v in A[a]['mk'].items():
            w=B[b]['mk'].get(k)
            if w and k.split('|')[0]in('tot','ah','ml'): d[(n,z)].append(abs(1/v[n]-1/w[n])*100)
for k,v in sorted(d.items()): print(k,len(v),'iguais ±0,1 pp %.0f%%'%(100*np.mean(np.array(v)<.1)),'mediana %.2f p90 %.2f'%(np.median(v),np.quantile(v,.9)))
# fotografias incompletas: quantas e quando
inc=[r for r in R if r['falta']>=10]; print('fotografias a que faltam ≥10 jogos:',len(inc),collections.Counter(f(r['ts'])[:5] for r in inc)); print([(f(r['ts']),r['n'],r['falta']) for r in inc][:6])
import pickle; pickle.dump([{k:r[k] for k in('ts','n','falta','mud')} for r in R],open('/home/claude/w/runs2.pkl','wb'))
