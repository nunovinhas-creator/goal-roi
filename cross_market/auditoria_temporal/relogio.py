"""Quando mudam as odds, em minutos antes do início? (procura um acerto geral a hora fixa) — recolha própria, 1 ponto por jogo e fotografia útil."""
import pickle,json,numpy as np,collections
R=pickle.load(open('/home/claude/w/runs2.pkl','rb')); U=np.array(sorted(r['ts'] for r in R if r['mud']))
import gzip,datetime as dt; T0=lambda s:dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
num=collections.Counter(); den=collections.Counter(); f5=collections.Counter()
for l in gzip.open('/home/claude/rec/series.jsonl.gz','rt'):
    e=json.loads(l); ko=T0(e['starts']); fs=T0(e['first_seen']); m=collections.defaultdict(set)
    for k,rs in e['mk'].items():
        for a,_ in rs[1:]: m[T0(a)].add(k.split('|')[0]+(k.split('|')[1] if k[:2]=='tt' else ''))
    for u in U[(U>fs)&(U<ko)&(U>ko-6*3600)]:
        b=int((ko-u)/900); den[b]+=1; num[b]+=u in m; f5[b]+=len(m.get(u,()))==5
print({('%d-%d'%(15*b,15*b+15)):('%.0f%%'%(100*num[b]/den[b]),'5 fam %.0f%%'%(100*f5[b]/den[b])) for b in sorted(den)})
