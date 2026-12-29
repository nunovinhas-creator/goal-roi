"""A regra de scripts/melhores_odds.py no passado: por jogo, a sugestão que mais paga acima da mínima (50 % ou mais, odd mínima de 1,40 ou
mais), comprada à odd mais alta ou à média das casas na mesma tarde. Compara quatro referências para o preço justo e junta triplas ao acaso do
mesmo dia. Nas triplas as três odds podem ser de casas diferentes, e uma tripla só se faz numa casa: o valor delas é um tecto, não uma medida.

  python3 research/predictor/melhor_odd.py dados.npz
"""
import sys

import numpy as np
Z=np.load(sys.argv[1]); ep=Z['ep'].astype(str); hg,ag=Z['hg'],Z['ag']; sem=(Z['dia']-4)//7; m=hg-ag+Z['ahh']; n=len(hg)
ln=np.abs(Z['ahh']); boa=(np.abs(ln*2-np.round(ln*2))<1e-6)&(ln<=1.5)
ah=lambda s:(lambda o:np.where(s*m>.3,o-1,np.where(s*m>-.3,0,-1)))
MK=[('_x',0,'MaxH','AvgH',lambda o:np.where(hg>ag,o-1,-1)),('_x',2,'MaxA','AvgA',lambda o:np.where(hg<ag,o-1,-1)),('_o',0,'MaxO','AvgO',lambda o:np.where(hg+ag>2.5,o-1,-1)),('_o',1,'MaxU','AvgU',lambda o:np.where(hg+ag<2.5,o-1,-1)),('_a',0,'MaxAHH','AvgAHH',ah(1)),('_a',1,'MaxAHA','AvgAHA',ah(-1))]
def ci(x,s):
    u,i=np.unique(s,return_inverse=True); a=np.bincount(i,x); c=np.bincount(i); r=np.random.default_rng(1).integers(0,len(u),(1000,len(u))); v=a[r].sum(1)/c[r].sum(1); return '%+5.1f %% (%+.1f a %+.1f)'%(100*x.mean(),*(100*np.percentile(v,[2.5,97.5])))
logit=lambda p:np.log(p/(1-p))
def regra(P,lim=0.,mk=MK):
    B=np.full(n,-9.);L=np.full(n,np.nan);LA=np.full(n,np.nan);C=np.full(n,np.nan);H=np.full(n,np.nan)
    for t,k,mx,av,lu in mk:
        p=P(t)[:,k]; o,a=Z[mx],Z[av]; pc=np.where(np.isfinite(Z['PSC'+t][:,k]),Z['PSC'+t][:,k],Z['AvgC'+t][:,k]); pc=np.where(t!='_a',pc,np.where(Z['ahh']==Z['ahc'],pc,np.nan))
        e=np.where(np.isfinite(p)&(p>=.5)&(p<=1/1.4)&(o<1.25*a)&(boa if t=='_a' else True),o*p-1,-9); q=e>B
        B=np.where(q,e,B); L=np.where(q,lu(o),L); LA=np.where(q,lu(a),LA); C=np.where(q,o*pc-1,C); H=np.where(q,p,H)
    return B>=lim,L,LA,C,H
refs={'Pinnacle':lambda t:Z['PS'+t],'média das casas':lambda t:Z['Avg'+t],'Pinnacle e média, a mais exigente':lambda t:np.minimum(Z['PS'+t],Z['Avg'+t]),'Pinnacle, ou média se não houver':lambda t:np.where(np.isfinite(Z['PS'+t]),Z['PS'+t],Z['Avg'+t])}
for nome,P in refs.items():
    print('\n##',nome)
    for lim in (0.,.01,.02,.03):
        q,L,LA,C,H=regra(P,lim)
        for tit,c in (('2019/20–2022/23',np.isin(ep,['1920','2021','2122','2223'])),('2023/24–2025/26',np.isin(ep,['2324','2425','2526'])),('2026/27',ep=='2627')):
            w=q&c
            if w.sum()<60: continue
            f=w&np.isfinite(C); print('  +%d %% %-16s n %6d (%.0f por semana) acerto %.1f prev %.1f  ROI mais alta %s  média %s  contra o fecho %+.1f %%'%(100*lim,tit,w.sum(),w.sum()/len(np.unique(sem[c])),100*(L[w]>0).mean(),100*H[w].mean(),ci(L[w],sem[w]),ci(LA[w],sem[w]),100*C[f].mean()))

print('\n## Triplas ao acaso do mesmo dia, regra em uso (tecto: as odds podem ser de casas diferentes)')
q, L, LA, C, H = regra(refs['Pinnacle, ou média se não houver'])
for tit, c in (('2019/20–2022/23', np.isin(ep, ['1920', '2021', '2122', '2223'])), ('2023/24–2025/26', np.isin(ep, ['2324', '2425', '2526']))):
    B, S, g = [], [], np.random.default_rng(0)
    for _ in range(20):
        for d in np.unique(Z['dia'][q & c]):
            v = np.flatnonzero(q & c & (Z['dia'] == d))
            v = g.permutation(v)[:len(v) // 3 * 3].reshape(-1, 3)
            if len(v):
                B.append((1 + L[v]).prod(1) - 1)
                S.append(sem[v[:, 0]])
    B, S = np.concatenate(B), np.concatenate(S)
    print('  %-16s triplas %d  acerto %.1f %%  ROI %s' % (tit, len(B) // 20, 100 * (B > 0).mean(), ci(B, S)))
