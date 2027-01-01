import hashlib, json, io, os, re, shutil, tempfile, zipfile
from pathlib import Path
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parent
REPO='lumingtao/CheeseLive'
BASE='https://api.github.com/repos/'+REPO
ASSET='CheeseLiveV5.zip'
MAN='CheeseLiveV5.manifest'
FILES=('layout.py','update.py','CheeseLiveV5.py','dice/16x16.png','dice/32x32.png','dice/64x64.png','LICENSE','使用说明.txt',MAN)
VERSION='5.3.2'

def get(url):
    with urlopen(Request(url,headers={'User-Agent':'CheeseLive/'+VERSION}),timeout=7) as r:
        if not r.geturl().startswith('https://'): raise ValueError('HTTPS required')
        data=r.read(2000001)
        if len(data)>2000000: raise ValueError('包体过大')
        return data

def check():
    meta=json.loads(get(BASE))
    if meta['owner']['id']!=65004493 or meta['full_name']!=REPO:
        raise ValueError('仓库身份不匹配')
    rel=json.loads(get(BASE+'/releases/latest'))
    tag=rel['tag_name']
    if not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+',tag): raise ValueError('版本格式异常')
    if tuple(map(int,tag[1:].split('.')))<=tuple(map(int,VERSION.split('.'))): return None
    asset=next(a for a in rel['assets'] if a['name']==ASSET)
    url='https://github.com/'+REPO+'/releases/download/'+tag+'/'+ASSET
    if asset['browser_download_url']!=url or not asset.get('digest'): raise ValueError('缺少可信下载信息')
    return tag[1:],url,asset['digest'],(rel.get('body') or '')[:500]

def install(info,data):
    if 'sha256:'+hashlib.sha256(data).hexdigest()!=info[2]: raise ValueError('校验失败')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist())>4000000: raise ValueError('解压体积异常')
        blobs={f:z.read('CheeseLiveV5/'+f) for f in FILES}
    meta=json.loads(blobs[MAN])
    if meta['version']!=info[0] or meta['id']!=json.loads((ROOT/MAN).read_bytes())['id']:
        raise ValueError('插件身份或版本错误')
    for f,b in blobs.items():
        if f.endswith('.py'): compile(b,f,'exec')
        if (ROOT/f).resolve().parent not in (ROOT,ROOT/'dice'): raise ValueError('路径异常')
    backup=Path(tempfile.mkdtemp(prefix='CheeseLive-backup-',dir=Path.home()))
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        for f,b in blobs.items():
            dest=backup/f
            dest.parent.mkdir(exist_ok=True)
            shutil.copy2(ROOT/f,dest)
            (Path(tmp)/Path(f).name).write_bytes(b)
        done=[]
        try:
            for f in FILES:
                os.replace(Path(tmp)/Path(f).name,ROOT/f)
                done.append(f)
        except Exception:
            for f in reversed(done): shutil.copy2(backup/f,ROOT/f)
            raise
    return backup
