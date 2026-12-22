"""Nas mudanças a ~2 h e ~4 h do início: muda a probabilidade sem margem, ou só a margem? Por mercado, contra as restantes mudanças."""
import gzip,json,collections,datetime as dt,numpy as np
T0=lambda s:dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
D=collections.defaultdict(list); njog=collections.defaultdict(set)
for l in gzip.open('/home/claude/rec/series.jsonl.gz','rt'):
    e=json.loads(l); ko=T0(e['starts']); mk=collections.defaultdict(dict)
    for k,rs in e['mk'].items(): mk[k.rsplit('|',1)[0]][k.rsplit('|',1)[1]]=[(T0(a),o) for a,o in rs]
    for m,ld in mk.items():
        n=3 if m=='ml' else 2
        if len(ld)<n: continue
        lados=sorted(ld); ts=sorted({t for s in ld.values() for t,_ in s if t<ko}); est=None
        ptr={x:[v for v in ld[x]] for x in lados}
        for t in ts:
            cur=[]
            for x in lados:
                v=[o for a,o in ptr[x] if a<=t]
                if not v: break
                cur.append(1/v[-1])
            if len(cur)<n: continue
            s=sum(cur); p=[c/s for c in cur]
            if est is not None:
                h=(ko-t)/60; b='105-120' if 100<=h<=121 else '225-240' if 220<=h<=241 else 'outras (<6 h)' if h<360 else None
                if b: f=m.split('|')[0]; D[(f,b)].append((100*max(abs(a-c) for a,c in zip(p,est[0])),100*(s-1)-100*(est[1]-1))); njog[(f,b)].add(e['event_id'])
            est=(p,s)
for k in sorted(D): 
    a=np.array(D[k]); print(k,'n',len(a),'jogos',len(njog[k]),'| |Δprob| mediana %.2f pp, <0,3 pp %.0f%%'%(np.median(a[:,0]),100*(a[:,0]<.3).mean()),'| Δmargem mediana %.2f pp, margem desce >0,5 pp em %.0f%%, sobe %.0f%%'%(np.median(a[:,1]),100*(a[:,1]<-.5).mean(),100*(a[:,1]>.5).mean()))
