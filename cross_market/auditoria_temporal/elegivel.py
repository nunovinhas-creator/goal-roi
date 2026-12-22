import pickle,json,re,collections,sys,numpy as np,datetime as dt
sys.path.insert(0,'/home/claude/goal-roi/scripts'); sys.path.insert(0,'/home/claude/goal-roi')
import settlement as st
cob,preco,quot,KO=pickle.load(open('/home/claude/w/aud.pkl','rb')); G=json.load(open('/home/claude/d/pinnapi-dados/pinnapi_estado.json'))['games']; C=collections.Counter
FAM=('tot','tt_home','tt_away','ml','ah'); MOM=(360,240,120,60,30); dia=lambda i:dt.datetime.fromtimestamp(KO[i],dt.timezone.utc).strftime('%Y-%m-%d')
N=len(G); jov=lambda g:bool(re.search(r'\bU ?\d\d\b|Youth|Reserve|Primavera|Junior',g['league']+' '+g['home']+' '+g['away'],re.I))
def ok(i,D,f,lim,niv): x=cob.get((i,D,f)); return x is not None and x[niv]<=lim+1e-6
print('A. % de jogos com pelo menos uma linha completa e confirmada, por família, momento e limite'); 
for niv,nome in((0,'estrita'),(1,'com par')):
    for lim in(30,60,120):
        print(nome,'≤%d min'%lim)
        for D in MOM: 
            v={f:sum(ok(i,D,f,lim,niv) for i in G) for f in FAM}; c5=sum(all(ok(i,D,f,lim,niv) for f in FAM) for i in G); print('   %3d'%D,{f:'%.0f%%'%(100*x/N) for f,x in v.items()},'5 famílias',c5,'%.1f%%'%(100*c5/N))
        t=[i for i in G if all(ok(i,D,f,lim,niv) for D in MOM for f in FAM)]; print('    5 famílias nos 5 momentos:',len(t),'com resultado',sum(bool(G[i].get('ft')) for i in t))
print('\njogo visto com prova ≤30 min antes:',{D:'%.1f%%'%(100*sum(ok(i,D,'jogo',30,0) for i in G)/N) for D in MOM},'nos 5 momentos',sum(all(ok(i,D,'jogo',30,0) for D in MOM) for i in G))
P={'treino 08-14/12':('2026-12-08','2026-12-14'),'validação 15-21/12':('2026-12-15','2026-12-21')}
print('\nB. por período (≤30 min, estrita): jogos com as 5 famílias em cada momento | com resultado | com resultado sem escalões jovens')
for n,(a,b) in P.items():
    I=[i for i in G if a<=dia(i)<=b]; print(n,'jogos',len(I),'com resultado',sum(bool(G[i].get('ft')) for i in I))
    for D in MOM:
        t=[i for i in I if all(ok(i,D,f,30,0) for f in FAM)]; r=[i for i in t if G[i].get('ft')]; print('   %3d'%D,len(t),len(r),sum(not jov(G[i]) for i in r))
    for D1,D2 in((120,60),(60,30)):
        t=[i for i in I if all(ok(i,D,f,30,0) for f in FAM for D in(D1,D2))]; print('   par de momentos',D1,D2,len(t))
def dev(o,u): return (1/o)/(1/o+1/u)
def linha(I,D,filtro=None):
    out={}
    for (i,d,m),(o,u,est,par) in preco.items():
        if d!=D or i not in I or (filtro is not None and est>filtro): continue
        q=abs(dev(o,u)-.5)
        if i not in out or q<out[i][0]: out[i]=(q,m,o,u,est)
    return out
print('\nC. linha principal de totais: margem e movimento'); S=set(G)
for D in(360,120):
    for nome,f in(('todas as cotações com preço (Fase 1)',None),('só confirmadas ≤30 min nos dois instantes',30)):
        L=linha(S,D,f); d=[];mg=[];mc=[]
        for i,(q,m,o,u,e) in L.items():
            c=preco.get((i,0,m))
            if not c or (f is not None and c[2]>f): continue
            d.append(100*(dev(c[0],c[1])-dev(o,u))); mg.append(100*(1/o+1/u-1)); mc.append(100*(1/c[0]+1/c[1]-1))
        d=np.array(d); mg=np.array(mg); print('%3d min → início |'%D,nome,'| n',len(d),'margem %.1f%% → %.1f%% | DP %.2f pp | |Δ| mediano %.2f | sem movimento %.0f%% | passa meia margem %.0f%%'%(np.median(mg),np.median(mc),d.std(),np.median(abs(d)),100*(d==0).mean(),100*(abs(d)>mg/2).mean()))
