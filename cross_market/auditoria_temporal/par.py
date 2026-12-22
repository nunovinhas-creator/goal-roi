"""Quando um lado de uma linha muda, o outro lado vinha na mesma fotografia? (`lines` só grava com os dois lados presentes)"""
import json,gzip,collections
c=collections.Counter()
for l in gzip.open('/home/claude/rec/series.jsonl.gz','rt'):
    e=json.loads(l); mk=e['mk']
    for L,rows in e['lines'].items():
        g='%g'%float(L); o={r[0] for r in mk.get('tot|%s|over'%g,[])}; u={r[0] for r in mk.get('tot|%s|under'%g,[])}; b={r[0] for r in rows}
        c['mudanças de um lado']+=len(o|u); c['com os dois lados provados']+=len((o|u)&b); c['mudam os dois']+=len(o&u); c['só um muda']+=len(o^u); c['só um muda, outro presente']+=len((o^u)&b)
    for k in mk:
        p=k.split('|')
        if p[0] in('ah','tt') and p[-1] in('home','over'):
            q=k.rsplit('|',1)[0]+('|away' if p[-1]=='home' else '|under'); a={r[0] for r in mk[k]}; b={r[0] for r in mk.get(q,[])}; c[p[0]+' mudanças']+=len(a|b); c[p[0]+' mudam os dois']+=len(a&b)
print(dict(c)); print({k:round(c[k]/c[n],4) for k,n in(('com os dois lados provados','mudanças de um lado'),('só um muda','mudanças de um lado'),('só um muda, outro presente','só um muda'),('ah mudam os dois','ah mudanças'),('tt mudam os dois','tt mudanças'))})
