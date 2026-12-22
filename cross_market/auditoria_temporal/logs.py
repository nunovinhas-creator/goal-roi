import json,subprocess,zipfile,re,os,concurrent.futures as cf
runs=[r for r in json.load(open('/home/claude/w/runs.json')) if r['conclusion'] in('success','failure')]
B='https://api.github.com/repos/nunovinhas-creator/goal-roi/actions/runs/%d/logs'
def one(r):
    f='/home/claude/logs/%d.zip'%r['id']
    for k in range(3):
        if os.path.exists(f) and zipfile.is_zipfile(f): return r['id'],True
        subprocess.run(['curl','-sS','-L','-o',f,B%r['id']],capture_output=True)
    return r['id'],os.path.exists(f) and zipfile.is_zipfile(f)
with cf.ThreadPoolExecutor(6) as ex: res=list(ex.map(one,runs))
print(len(res),'ok',sum(b for _,b in res))
out=[]
for i,b in res:
    if not b: continue
    z=zipfile.ZipFile('/home/claude/logs/%d.zip'%i); t='\n'.join(z.read(n).decode('utf-8','replace') for n in z.namelist() if n.endswith('.txt') and '/' not in n)
    m=re.search(r'(\S+Z) jogos acompanhados nesta fotografia: (\d+) \(no estado: (\d+)\)',t); f=re.search(r'fichas fechadas: (\d+)',t)
    out.append({'id':i,'log':m and m.group(1),'n':m and int(m.group(2)),'estado':m and int(m.group(3)),'fechadas':f and int(f.group(1))})
json.dump(out,open('/home/claude/w/fotos_log.json','w')); print('com contagem',sum(o['n'] is not None for o in out)); print(out[:2],out[-2:])
