"""Auditoria temporal corrigida: a elegibilidade é decidida por jogo, mercado, linha e momento, só com provas do próprio jogo.

Provas de observação de uma cotação (selecção k) num instante t:
  alterada   : a recolha gravou uma odd nova de k em t (só grava quando muda, logo k vinha na fotografia);
  confirmada : totais 1,5-4,5: `lines` gravou a linha em t, o que exige os dois lados presentes (k vinha, sem mudar);
  par        : o outro lado da mesma linha mudou em t (não é prova formal; nos totais, onde se pode verificar, foi sempre verdade).
Prova de que o JOGO vinha na fotografia da execução r: alguma selecção dele mudou, ou a contagem do registo (n) é igual ao
nº de jogos por começar que o estado publicado por essa execução contém (vinham todos). Sem isso, não se sabe.
"""
import json,gzip,bisect,collections,datetime as dt,pickle,re,sys
C=collections.Counter; T0=lambda s:dt.datetime.fromisoformat(re.sub(r'(\.\d{6})\d*','\\1',s).replace('Z','+00:00')).timestamp()
MOM=(360,240,120,60,30); LADOS={'ml':3}
ev={}
for l in gzip.open('/home/claude/pres/cross-market-series-2026-12-22.jsonl.gz','rt'): e=json.loads(l); ev[e['event_id']]=e
V=json.load(gzip.open('/home/claude/w/versoes.json.gz','rt')); LOG={o['log']:o['n'] for o in json.load(open('/home/claude/w/fotos_log.json')) if o['n'] is not None}
G=json.load(open('/home/claude/d/pinnapi-dados/pinnapi_estado.json'))['games']
# ---- horas de recolha de cada execução: a hora gravada nas odds, ou o registo menos ~1 s quando nada mudou
mud=collections.defaultdict(set)                         # jogo -> instantes em que algo dele mudou
for i,e in ev.items():
    for rs in e['mk'].values(): mud[i].update(r[0] for r in rs)
    for rs in e['lines'].values(): mud[i].update(r[0] for r in rs)
hor=sorted({T0(t) for s in mud.values() for t in s}|{T0(e['first_seen']) for e in ev.values()})
runs=[]
for l in sorted(V):
    v=V[l]; L=T0(l); j=bisect.bisect_right(hor,L)-1; ts=hor[j] if j>=0 and L-hor[j]<=120 else L-1.0
    runs.append({'ts':ts,'n':LOG[l],'ev':{k:T0(s) for k,s in v['ev'].items()} if v else None,'seen':v and v['seen'],'muda':j>=0 and L-hor[j]<=120})
mudt={i:{T0(t) for t in s} for i,s in mud.items()}
for r in runs:   # fotografia repetida: >=20 jogos e nenhuma odd diferente em nenhum -> a fonte não actualizou; vazia: 0 jogos
    m=0 if r['ev'] is None else sum(r['ts'] in mudt.get(i,()) for i in r['ev']); r['tipo']='vazia' if r['n']==0 else 'repetida' if r['n']>=20 and m==0 else 'útil'
print('fotografias',dict(C(r['tipo'] for r in runs))); u=sorted(r['ts'] for r in runs if r['tipo']=='útil'); gu=[(b-a)/60 for a,b in zip(u,u[1:])]; print('intervalo entre fotografias úteis: mediana %.1f, >60 min: %d'%(sorted(gu)[len(gu)//2],sum(x>60 for x in gu)),[(dt.datetime.fromtimestamp(u[k],dt.timezone.utc).strftime('%d/%m %H:%M'),round(x)) for k,x in enumerate(gu) if x>60])
st=C(); vistos=collections.defaultdict(list); poss=collections.defaultdict(list)
for r in runs:
    if r['ev'] is None: st['sem estado']+=1; continue
    U=[i for i,s in r['ev'].items() if s>r['ts']]; d=len(U)-r['n']; r['falta']=d
    st['todos provados' if d==0 else 'incompleta' if d>0 else 'n maior que o estado']+=1
    st['jogos esperados']+=len(U); st['jogos vistos (n)']+=r['n']
    for i in U:
        poss[i].append(r['ts'])
        if (d==0 and r['tipo']=='útil') or r['ts'] in mudt.get(i,()): vistos[i].append(r['ts'])
        elif r['tipo']!='útil': st['par jogo-foto em fotografia vazia ou repetida']+=1
        elif d!=0: st['par jogo-foto sem prova']+=1
        st['pares jogo-foto']+=1
print('EXECUÇÕES',len(runs),dict(st)); f=[r['falta'] for r in runs if r.get('falta')]; print('faltas quando incompleta: mediana',sorted(f)[len(f)//2] if f else 0,'máx',max(f or [0]),'fotografias sem nenhuma mudança',sum(not r['muda'] for r in runs))
ts=sorted(r['ts'] for r in runs); g=[(b-a)/60 for a,b in zip(ts,ts[1:])]; g2=sorted(g); print('intervalo entre execuções: mediana %.1f p99 %.0f máx %.0f; >60 min: %d'%(g2[len(g)//2],g2[int(.99*len(g))],g2[-1],sum(x>60 for x in g)),[ (dt.datetime.fromtimestamp(ts[i],dt.timezone.utc).strftime('%d/%m %H:%M'),round(x)) for i,x in enumerate(g) if x>60])
# ---- linhas retiradas: a 1.ª execução depois da PR #248 diz, para os jogos em aberto, que selecções já não vinham
def fam(k): p=k.split('|'); return 'tt_'+p[1] if p[0]=='tt' else p[0]
q=C(); pv=None
for r in runs:
    if not r['seen']: continue
    if pv is None: pv=r['ts']; print('1.ª execução com last_seen:',dt.datetime.fromtimestamp(pv,dt.timezone.utc))
    if r['ts']>pv+1: continue
    for i,(ls,go) in r['seen'].items():
        if i not in ev or not ls or abs(T0(ls)-r['ts'])>1: continue
        for k,rs in ev[i]['mk'].items():
            v=[T0(x[0]) for x in rs if T0(x[0])<=r['ts']]
            if not v: continue
            h=(r['ts']-v[-1])/60; b='muda agora' if h<.1 else '<=60' if h<=60 else '60-240' if h<=240 else '>240'; aus=k in (go or {})
            q[(b,aus)]+=1
print('estado das selecções na 1.ª fotografia com prova (idade da última mudança):',{b:{'presentes':q[(b,False)],'retiradas':q[(b,True)],'% retiradas':round(100*q[(b,True)]/max(1,q[(b,True)]+q[(b,False)]),1)} for b in('muda agora','<=60','60-240','>240')})
# ---- por cotação e momento
def obs(e):
    """selecção -> (instantes em que mudou, instantes em que foi confirmada sem mudar, instantes 'par')"""
    o={}
    par=collections.defaultdict(set)
    for k,rs in e['mk'].items():
        t={T0(x[0]) for x in rs}; o[k]=[t,set(),set()]; par[k.rsplit('|',1)[0]]|=t
    for L,rs in e['lines'].items():
        for s in('over','under'):
            k='tot|%g|%s'%(float(L),s)
            if k in o: o[k][1]|={T0(x[0]) for x in rs}-o[k][0]
    for k in o: o[k][2]=par[k.rsplit('|',1)[0]]-o[k][0]-o[k][1]
    return o
def ult(s,t):
    v=[x for x in s if x<=t]; return max(v) if v else None
FAM=('tot','tt_home','tt_away','ml','ah'); LIM=(30,60,120)
quot=collections.defaultdict(C); cob={}; preco={}
for i,g_ in G.items():
    e=ev[i]; ko=T0(e['starts']); o=obs(e); merc=collections.defaultdict(list)
    for k in o: merc[k.rsplit('|',1)[0]].append(k)
    for D in MOM+(0,):
        t=ko-D*60-(1 if D==0 else 0); vs=[x for x in vistos.get(i,()) if x<=t]; jv=vs[-1] if vs else None; jog=jv is not None and t-jv<=1800
        idade={}
        for k,(a,c,p) in o.items():
            ua=ult(a,t)
            if ua is None: quot[(D,fam(k))]['ainda não vista']+=1; continue
            uc=max(x for x in(ua,ult(c,t)) if x is not None); up=max(x for x in(uc,ult(p,t)) if x is not None)
            idade[k]=((t-ua)/60,(t-uc)/60,(t-up)/60)
            quot[(D,fam(k))]['alterada <=30 min' if t-ua<=1800 else 'inalterada, confirmada <=30 min' if t-uc<=1800 else 'provável pelo par <=30 min' if t-up<=1800 else 'desconhecida: jogo visto, odd sem prova' if jog else 'desconhecida: sem prova de recolha do jogo']+=1
        for m,ks in merc.items():
            n=3 if m=='ml' else 2
            if len(ks)<n or any(k not in idade for k in ks): continue
            f=fam(ks[0]); est=max(idade[k][1] for k in ks); pr=max(idade[k][2] for k in ks)
            x=cob.setdefault((i,D,f),[1e9,1e9]); x[0]=min(x[0],est); x[1]=min(x[1],pr)
            if f=='tot':
                pv_=[[r for r in e['mk'][k] if T0(r[0])<=t][-1][1] for k in sorted(ks)]     # over, under em vigor na última observação
                preco[(i,D,m)]=(pv_[0],pv_[1],est,pr)
        cob[(i,D,'jogo')]=[(t-jv)/60 if jv else 1e9]*2
pickle.dump((cob,preco,{k:dict(v) for k,v in quot.items()},{i:T0(ev[i]['starts']) for i in G}),open('/home/claude/w/aud.pkl','wb'))
print('\nCOTAÇÕES por estado (todas as selecções dos jogos terminados)')
for D in MOM:
    c=C(); [c.update(quot[(D,f)]) for f in FAM]; n=sum(c.values()); print(D,n,{k:'%.1f%%'%(100*v/n) for k,v in c.most_common()})
