"""Uma linha por jogo, só com o que se sabia antes do dia do jogo: 124 medidas (golos, remates, cantos, cartões, Elo, descanso, árbitro…)
e as odds de sexta ou terça e de fecho, sem margem. 18 ligas, 2019/20 a 2026/27, football-data.co.uk. Demora cerca de 4 minutos.

  python3 research/predictor/dados.py PASTA_DOS_CSV dados.npz        (PASTA_DOS_CSV/2425/E0.csv, ...)
"""
import glob, os, sys, collections, warnings
import numpy as np, pandas as pd
warnings.filterwarnings('ignore')
F, SAIDA = sys.argv[1:3]
L=[]
for f in sorted(glob.glob(F+'/*/*.csv')):
    d=pd.read_csv(f,encoding='utf-8-sig',encoding_errors='replace',low_memory=False,on_bad_lines='skip'); d['ep']=f.split('/')[-2]; L.append(d)
D=pd.concat(L,ignore_index=True)
D['Date']=pd.to_datetime(D['Date'],dayfirst=True,format='mixed',errors='coerce')
D=D[D.Date.notna()&D.FTHG.notna()&D.FTAG.notna()].sort_values(['Date','Div','Time'],kind='stable').reset_index(drop=True)
num=lambda c: pd.to_numeric(D[c],errors='coerce').to_numpy(float) if c in D else np.full(len(D),np.nan)
def pot(O):
    O=O.copy(); O[~(O>1).all(1)]=np.nan; s=(1/O).sum(1); O[(s<.97)|(s>1.25)]=np.nan
    P=np.full(O.shape,np.nan); q=np.isfinite(O).all(1); o=O[q]; a=np.full(len(o),.2); b=np.full(len(o),5.)
    for _ in range(50):
        k=(a+b)/2; g=((1/o)**k[:,None]).sum(1)>1; a=np.where(g,k,a); b=np.where(g,b,k)
    P[q]=(1/o)**k[:,None]; P[q]/=P[q].sum(1,keepdims=True); return P
M={}
for c in ('PS','Avg','B365','BFE','Max'):
    p='P' if c=='PS' else c
    for fim in ('','C'):
        M[c+fim+'_x']=pot(np.stack([num(c+fim+x) for x in 'HDA'],1)); M[c+fim+'_o']=pot(np.stack([num(p+fim+'>2.5'),num(p+fim+'<2.5')],1))
        M[c+fim+'_a']=pot(np.stack([num(p+fim+'AHH'),num(p+fim+'AHA')],1))
n=len(D); hg,ag=num('FTHG'),num('FTAG')
S={'g':(hg,ag),'s':(num('HS'),num('AS')),'t':(num('HST'),num('AST')),'c':(num('HC'),num('AC')),'k':(num('HY')+2*np.nan_to_num(num('HR')),num('AY')+2*np.nan_to_num(num('AR'))),'h':(num('HTHG'),num('HTAG'))}
pais=np.array([x.rstrip('0123456789') for x in D.Div]); dia=D.Date.to_numpy(); H=D.HomeTeam.astype(str).to_numpy(); A=D.AwayTeam.astype(str).to_numpy()
fx=np.where(np.isfinite(M['PSC_x']),M['PSC_x'],M['AvgC_x']); fo=np.where(np.isfinite(M['PSC_o']),M['PSC_o'],M['AvgC_o'])
hist=collections.defaultdict(list); elo=collections.defaultdict(lambda:1500.); at=collections.defaultdict(float); de=collections.defaultdict(float)
lig=collections.defaultdict(lambda:collections.deque(maxlen=400)); ref=collections.defaultdict(lambda:collections.deque(maxlen=60)); h2h=collections.defaultdict(list)
nomes=None; X=[]
def res(v,k,col):
    v=v[-k:]; a=np.array([x[col] for x in v],float); a=a[np.isfinite(a)]; return a.mean() if len(a)>=min(4,k) else np.nan
R=D.Referee.astype(str).to_numpy() if 'Referee' in D else np.array(['']*n)
hora=pd.to_numeric(D.Time.astype(str).str[:2],errors='coerce').to_numpy(float)
def linha(i):
    out={}; d=D.Div[i]; lg=lig[d]
    mu=np.mean([a+b for a,b in lg])/2 if len(lg)>=60 else np.nan; out['mu']=mu; out['hadv']=np.mean([a-b for a,b in lg]) if len(lg)>=60 else np.nan
    for q,t,o in (('H',H[i],A[i]),('A',A[i],H[i])):
        k=(pais[i],t); v=hist[k]; out[q+'n']=len(v); out[q+'elo']=elo[k]; out[q+'at']=at[k]; out[q+'de']=de[k]
        for w in (5,10,20,38):
            for j,nm in enumerate(('gf','ga','sf','sa','tf','ta','cf','ca','kf','ka','hf','ha','sx','so')):
                if w in (5,38) and nm in ('cf','ca','kf','ka','hf','ha'): continue
                out[f'{q}{nm}{w}']=res(v,w,j)
        vv=[x for x in v if x[14]==(q=='H')]
        for j,nm in ((0,'gf'),(1,'ga'),(4,'tf'),(5,'ta'),(12,'sx')): out[f'{q}{nm}L']=res(vv,10,j)
        out[q+'desc']=min(30,(dia[i]-v[-1][15])/np.timedelta64(1,'D')) if v else np.nan
        out[q+'c14']=sum((dia[i]-x[15])/np.timedelta64(1,'D')<=14 for x in v[-6:])
        out[q+'ep']=sum(x[16]==D.ep[i] for x in v[-50:])
        ep=[x for x in v[-50:] if x[16]==D.ep[i]]; out[q+'pts']=np.mean([3*(x[0]>x[1])+(x[0]==x[1]) for x in ep]) if len(ep)>=4 else np.nan
    r=ref[(pais[i],R[i])]; out['rg']=np.mean([x[0] for x in r]) if len(r)>=10 else np.nan; out['rk']=np.mean([x[1] for x in r]) if len(r)>=10 else np.nan
    z=h2h[(pais[i],)+tuple(sorted((H[i],A[i])))][-6:]; out['h2g']=np.mean([x[0] for x in z]) if len(z)>=2 else np.nan; out['h2n']=len(z)
    out['mes']=pd.Timestamp(dia[i]).month; out['ds']=pd.Timestamp(dia[i]).dayofweek; out['hora']=hora[i]
    return out
def fecha(i):
    a,b=(pais[i],H[i]),(pais[i],A[i]); e=1/(1+10**(-(elo[a]+60-elo[b])/400)); s=(hg[i]>ag[i])+.5*(hg[i]==ag[i]); k=20*(1+.5*min(3,abs(hg[i]-ag[i])))/1.5
    elo[a]+=k*(s-e); elo[b]-=k*(s-e); lg=lig[D.Div[i]]
    if len(lg)>=60:
        mh=np.mean([x for x,_ in lg]); ma=np.mean([y for _,y in lg]); lh,la=mh*np.exp(at[a]+de[b]),ma*np.exp(at[b]+de[a]); c=.045
        tH=np.nan_to_num(S['t'][0][i],nan=hg[i]/.31)*.31; tA=np.nan_to_num(S['t'][1][i],nan=ag[i]/.31)*.31; yh,ya=.5*hg[i]+.5*tH,.5*ag[i]+.5*tA
        for u,v,y,l in ((a,b,yh,lh),(b,a,ya,la)): at[u]+=c*(y-l); de[v]+=c*(y-l)
    lg.append((hg[i],ag[i]))
    p=fx[i]; o=fo[i]; sx=(hg[i]>ag[i])+.5*(hg[i]==ag[i])-(p[0]+.5*p[1]); so=(hg[i]+ag[i]>2.5)-o[0]
    for q,(u,x,y,sg) in enumerate(((a,0,1,1),(b,1,0,-1))):
        hist[u].append([S[z][w][i] for z in 'gstckh' for w in (x,y)]+[sg*sx,so,q==0,dia[i],D.ep[i]])
    ref[(pais[i],R[i])].append((hg[i]+ag[i],S['k'][0][i]+S['k'][1][i])); h2h[(pais[i],)+tuple(sorted((H[i],A[i])))].append((hg[i]+ag[i],))
esp=[]; ant=None
for i in range(n):
    if dia[i]!=ant:
        for j in esp: fecha(j)
        esp=[]; ant=dia[i]
    X.append(linha(i)); esp.append(i)
X=pd.DataFrame(X); X['liga']=pd.Categorical(D.Div).codes
np.savez_compressed(SAIDA,X=X.to_numpy(np.float32),nomes=np.array(X.columns,str),ep=D.ep.to_numpy(str),div=D.Div.to_numpy(str),dia=dia.astype('datetime64[D]').astype(int),hg=hg,ag=ag,ahh=num('AHh'),ahc=num('AHCh'),
  MaxH=num('MaxH'),MaxD=num('MaxD'),MaxA=num('MaxA'),MaxO=num('Max>2.5'),MaxU=num('Max<2.5'),MaxAHH=num('MaxAHH'),MaxAHA=num('MaxAHA'),AvgH=num('AvgH'),AvgD=num('AvgD'),AvgA=num('AvgA'),AvgO=num('Avg>2.5'),AvgU=num('Avg<2.5'),AvgAHH=num('AvgAHH'),AvgAHA=num('AvgAHA'),
  PSH=num('PSH'),PSD=num('PSD'),PSA=num('PSA'),PO=num('P>2.5'),PU=num('P<2.5'),PAHH=num('PAHH'),PAHA=num('PAHA'),**M)
print(X.shape, {k:int(np.isfinite(v[:,0]).sum()) for k,v in M.items()})
