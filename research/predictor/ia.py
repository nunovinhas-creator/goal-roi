"""A IA contra a Pinnacle: árvores (LightGBM), rede neuronal, floresta e o conjunto, a partir da odd de sexta ou terça. Treina com as épocas
anteriores e mede na seguinte. Ganho = quanto baixa o erro (log loss × 10 000) face à Pinnacle sem margem; intervalos por semana.

  python3 research/predictor/ia.py dados.npz [H D A O AH]        (precisa de numpy, scikit-learn e lightgbm; cerca de 20 minutos)
"""
import numpy as np, lightgbm as lgb, sys, warnings, time
from sklearn.neural_network import MLPClassifier
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import QuantileTransformer
warnings.filterwarnings('ignore')
Z=np.load(sys.argv[1]); X=Z['X']; nm=list(Z['nomes']); ep=Z['ep'].astype(str); hg,ag=Z['hg'],Z['ag']
logit=lambda p:np.log(p/(1-p)); sig=lambda x:1/(1+np.exp(-x))
ll=lambda y,p:-(y*np.log(p)+(1-y)*np.log(1-p))
sem=((Z['dia']-4)//7)
# diferenças entre equipas ajudam as árvores
ix={k:i for i,k in enumerate(nm)}
dif=[]
for k in [x[1:] for x in nm if x[0]=='H' and 'A'+x[1:] in ix]:
    dif+= [X[:,ix['H'+k]]-X[:,ix['A'+k]], X[:,ix['H'+k]]+X[:,ix['A'+k]]]
XX=np.column_stack([X]+dif)
def mk(b): return np.column_stack([logit(np.clip(Z[b+'_x'],.01,.99)),logit(np.clip(Z[b+'_o'][:,:1],.01,.99)),logit(np.clip(Z[b+'_a'][:,:1],.01,.99))])
P=mk('PS'); A=mk('Avg'); B=mk('B365')
MF=np.column_stack([P,A-P,B-P,Z['ahh'][:,None]])
EP=['1920','2021','2122','2223','2324','2425','2526']
def alvo(t):
    if t in 'HDA': k='HDA'.index(t); return [hg>ag,hg==ag,hg<ag][k].astype(float), Z['PS_x'][:,k], Z['PSC_x'][:,k]
    if t=='O': return (hg+ag>2.5).astype(float), Z['PS_o'][:,0], Z['PSC_o'][:,0]
    if t=='AH':
        # só linhas de meio golo: nas outras há devoluções e meias apostas, e tirá-las do alvo criava um ganho falso (+57)
        y=np.where(np.abs(np.abs(Z['ahh']*2)%2-1)<1e-6,(hg-ag+Z['ahh']>0).astype(float),np.nan); return y, Z['PS_a'][:,0], np.where(Z['ahh']==Z['ahc'],Z['PSC_a'][:,0],np.nan)
def boot(d,s,B=1000,seed=1):
    u,i=np.unique(s,return_inverse=True); a=np.bincount(i,d); c=np.bincount(i); r=np.random.default_rng(seed).integers(0,len(u),(B,len(u)))
    v=a[r].sum(1)/c[r].sum(1); return np.percentile(v,[2.5,97.5])
def lg(par,F,y,o,tr,va,seeds=3,rounds=None):
    out=[]; its=[]
    for s in range(seeds):
        d=lgb.Dataset(F[tr],y[tr],init_score=o[tr]); v=lgb.Dataset(F[va],y[va],init_score=o[va])
        p=dict(objective='binary',learning_rate=.02,num_leaves=8,min_data_in_leaf=400,feature_fraction=.3,bagging_fraction=.7,bagging_freq=1,lambda_l2=20,verbose=-1,num_threads=2,seed=s,boost_from_average=False,**par)
        m=lgb.train(p,d,1500 if rounds is None else rounds,valid_sets=[v],callbacks=[lgb.early_stopping(80,verbose=False)] if rounds is None else None); its.append(m.best_iteration or rounds); out.append(m)
    return out,its
if __name__=='__main__':
    for t in sys.argv[2:] or ('H','D','A','O','AH'):
        y,p,pc=alvo(t); ok=np.isfinite(y)&np.isfinite(p)&np.isfinite(P).all(1); o=logit(np.clip(p,.01,.99)); T=time.time()
        guard={}
        for te in ('2223','2324','2425','2526'):
            i=EP.index(te); va=ok&(ep==EP[i-1]); tr=ok&np.isin(ep,EP[:i-1]); al=tr|va; q=ok&(ep==te)
            res={'mercado':p[q]}
            c=LogisticRegression(C=1e6).fit(o[al,None],y[al]); res['recalibrado']=c.predict_proba(o[q,None])[:,1]
            for nome,F in (('árvores: estatísticas',XX),('árvores: outras casas',MF),('árvores: tudo',np.column_stack([XX,MF]))):
                ms,its=lg({},F,y,o,tr,va); res[nome]=sig(o[q]+np.mean([m.predict(F[q],raw_score=True,num_iteration=m.best_iteration) for m in ms],0)); guard.setdefault(nome,[]).append(int(np.mean(its)))
            F=np.column_stack([XX,MF]); med=np.nanmedian(F[al],0); G=np.where(np.isfinite(F),F,med); sc=QuantileTransformer(output_distribution='normal',n_quantiles=200).fit(G[al]); g=sc.transform(G)/3; gg=np.column_stack([g,o])
            nn=np.mean([MLPClassifier((32,16),alpha=30,learning_rate_init=5e-4,batch_size=512,max_iter=12,random_state=s).fit(gg[al],y[al]).predict_proba(gg[q])[:,1] for s in range(4)],0); res['rede neuronal']=nn
            et=ExtraTreesClassifier(400,min_samples_leaf=60,max_features=.3,n_jobs=2,random_state=0).fit(gg[al],y[al]).predict_proba(gg[q])[:,1]; res['floresta']=et
            res['conjunto']=sig(np.mean([logit(np.clip(res[k],.01,.99)) for k in ('recalibrado','árvores: estatísticas','árvores: outras casas','árvores: tudo','rede neuronal','floresta')],0))
            res['fecho']=pc[q]
            guard.setdefault('_',[]).append((te,y[q],res,sem[q]))
        print('\n==',t,'árvores',{k:v for k,v in guard.items() if k!='_'},'%.0f s'%(time.time()-T))
        for k in guard['_'][0][2]:
            linhas=[]; D=[];S=[]
            for te,yy,r,s in guard['_']:
                d=ll(yy,np.clip(r['mercado'],.01,.99))-ll(yy,np.clip(r[k],.01,.99)); f=np.isfinite(d); linhas.append('%+6.1f'%(1e4*d[f].mean()))
                if te!='2526': D.append(d[f]);S.append(s[f])
            D=np.concatenate(D);S=np.concatenate(S); lo,hi=boot(D,S)
            print('%-24s ganho 22/23–24/25 %+6.1f (%+.1f a %+.1f)  n %d  por época'%(k,1e4*D.mean(),1e4*lo,1e4*hi,len(D)),*linhas,flush=True)
