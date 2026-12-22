"""2.ª via, sem partilhar código com auditoria.py: pandas sobre as linhas em bruto. Estrita: todos os lados de uma linha com registo nos 30 min antes do momento."""
import gzip,json,pandas as pd,numpy as np
G=json.load(open('/home/claude/d/pinnapi-dados/pinnapi_estado.json'))['games']; rows=[]; ko={}; fut=0; tot=0
for l in gzip.open('/tmp/ver/cross-market-series-2026-12-22.jsonl.gz','rt'):
    e=json.loads(l); tot+=1; fut+=e['starts']>='2026-12-23'
    if e['event_id'] not in G: continue
    i=e['event_id']; ko[i]=e['starts']
    for k,rs in e['mk'].items():
        for t,_ in rs: rows.append((i,k,t))
    for L,rs in e['lines'].items():
        for t,_,_ in rs: rows+=[(i,'tot|%g|over'%float(L),t),(i,'tot|%g|under'%float(L),t)]
print('jogos no arquivo',tot,'com início desde 23/12 (não usar):',fut)
d=pd.DataFrame(rows,columns=['i','k','t']).drop_duplicates(); d['m']=(pd.to_datetime(d.i.map(ko),utc=True)-pd.to_datetime(d.t,utc=True,format='ISO8601')).dt.total_seconds()/60
d['merc']=d.k.str.rsplit('|',n=1).str[0]; d['f']=np.where(d.k.str.startswith('tt'),d.k.str.split('|').str[:2].str.join('|'),d.k.str.split('|').str[0]); res={}
for D in(360,240,120,60,30):
    x=d[(d.m>=D)&(d.m<=D+30)].drop_duplicates(['i','k']); n=x.groupby(['i','f','merc']).k.nunique().reset_index(); ok=n[n.k==np.where(n.f=='ml',3,2)]
    c=ok.groupby('i').f.nunique(); res[D]=set(c.index[c==5]); print(D,'5 famílias:',len(res[D]))
t=set.intersection(*res.values()); dia=lambda i:ko[i][:10]
print('nos 5 momentos',len(t),'com resultado',sum(bool(G[i].get('ft')) for i in t),'treino',sum('2026-12-08'<=dia(i)<='2026-12-14' for i in t),'validação',sum('2026-12-15'<=dia(i)<='2026-12-21' for i in t))
B=json.load(open('/home/claude/d/pinnacle-dados/pinnacle_estado.json'))['games']; a=[g for g in B.values() if g['status']=='ok']; b=[g for g in a if '2026-12-08'<=g['kickoff'][:10]<='2026-12-17']
print('OddsPapi: jogos',len(a),'desde 08/12',len(b),'com resultado',sum(bool(g.get('ft')) for g in b),'| horas a 5,2 s:',round(len(b)*5.2/3600,1),round(len(a)*5.2/3600,1),'| antes de 08/12 com resultado',sum(bool(g.get('ft')) for g in a if g['kickoff'][:10]<'2026-12-08'))
p,n=57/75,75; z=1.96; c=(p+z*z/2/n)/(1+z*z/n); h=z*np.sqrt(p*(1-p)/n+z*z/4/n/n)/(1+z*z/n); print('76%% IC95 %.0f–%.0f%%'%(100*(c-h),100*(c+h)))
