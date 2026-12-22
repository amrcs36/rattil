import re, os, hashlib, base64, json
SRC='/downloads/rattil_engine_v1.html'
OUT='/downloads/rattil-web'
os.makedirs(OUT+'/assets', exist_ok=True)
s=open(SRC,encoding='utf-8').read()
EXT={'font/otf':'otf','font/ttf':'ttf','font/woff2':'woff2','font/woff':'woff','image/png':'png','image/jpeg':'jpg','image/svg+xml':'svg'}
pat=re.compile(r'data:(font/[a-z0-9.+-]+|image/[a-z0-9.+-]+);base64,([A-Za-z0-9+/=]+)')
seen={}; n=0; saved=0
def repl(m):
    global n, saved
    mime, b64 = m.group(1), m.group(2)
    h=hashlib.sha256(b64.encode()).hexdigest()[:10]
    name='%s-%s.%s'%(mime.split('/')[0], h, EXT.get(mime,'bin'))
    path=os.path.join(OUT,'assets',name)
    if name not in seen:
        open(path,'wb').write(base64.b64decode(b64)); seen[name]=len(b64)*3//4; n+=1
    saved += len(m.group(0))
    return 'assets/'+name
out=pat.sub(repl, s)
open(os.path.join(OUT,'index.html'),'w',encoding='utf-8').write(out)
print('extracted',n,'assets', 'raw bytes',sum(seen.values()))
print('html',len(s),'->',len(out))
json.dump(seen, open('/tmp/assets.json','w'))
