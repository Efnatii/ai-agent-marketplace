"""Add a separate pinned JavaScript analytics pack. No user npm project is edited."""
from pathlib import Path
import argparse,json,os,subprocess,shutil,sys,hashlib,tempfile
ROOT=Path(__file__).resolve().parent
VERSION='1.0.21'
LOCKS={'package-lock.json':'881cbe3642fdf0987ea90ece3672e6f008e463cc839cce03df17b8536ae30a7e','package.json':'abb15cccc23b67782a989201b66a1007d2042388d07677e46f033b4ab6e1b402'}
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def blob(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def safe(path):
    check(path.resolve()==path.absolute()and not path.is_symlink(),'Перенаправленный путь '+str(path))
    return path
def metadata():
    for file,h in LOCKS.items():check(blob(ROOT/(file+'.lock'))==h,file)
    lock=json.loads((ROOT/'package-lock.json.lock').read_bytes())
    for package,item in lock['packages'].items():
        if package:
            check(item['resolved'].startswith('https://registry.npmjs.org/')and item['integrity'].startswith('sha512-')and not item.get('hasInstallScript'),'Проверьте '+package)
    return lock
def tree(root):
    return {p.relative_to(root).as_posix():blob(safe(p))for p in sorted(root.rglob('*')) if p.is_file() and p!=root/'verified.json'}
def verify(root):
    safe(root);lock=metadata()
    for k,h in LOCKS.items():check(blob(root/k)==h,k)
    for k,v in lock['packages'].items():
        if k:
            f=safe(root/k/'package.json')
            check(json.loads(f.read_bytes())['version']==v['version'],k)
    audit=json.loads((root/'verified.json').read_bytes())
    check(audit==tree(root),'Нарушен состав или содержимое пакета.')
    return {'version':VERSION,'packages':len(lock['packages'])-1,'files':len(audit),'manifest':blob(root/'verified.json')}
def install(root,cache=None,offline=False,verify_only=False):
    metadata()
    if not root.is_absolute():raise ValueError('Укажите абсолютный каталог пакетов Native.')
    safe(root);d=safe(root/'analytics');dest=safe(d/VERSION)
    if dest.exists()or verify_only:return verify(dest)
    env=json.loads(safe(root/'runtimes.json').read_bytes())
    node=Path(env['node']);npm=Path(env['npm'])
    if npm.name.lower()=='npm.cmd':npm=npm.parent/'node_modules/npm/bin/npm-cli.js'
    check(all(p.is_absolute()and p.is_file()for p in (node,npm)),'Проверьте node и npm в runtimes.json.')
    d.mkdir(parents=True,exist_ok=True);safe(d)
    stage=Path(tempfile.mkdtemp(prefix='analytics-',dir=d));safe(stage)
    try:
        for k in LOCKS:shutil.copyfile(ROOT/(k+'.lock'),stage/k)
        argv=[str(node),str(npm),'ci','--no-fund','--no-audit','--ignore-scripts','--registry=https://registry.npmjs.org',
              '--cache='+str(cache or root/'cache/npm'),'--fetch-retries=1','--fetch-timeout=30000']
        if offline:argv.append('--offline')
        subprocess.run(argv,cwd=stage,stdin=subprocess.DEVNULL,check=True,timeout=240,shell=False,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        (stage/'verified.json').write_text(json.dumps(tree(stage),indent=2,sort_keys=True),'utf8')
        verify(stage)
        check(not dest.exists(),'Версия уже установлена. Выполните проверку.')
        stage.rename(dest)
        return verify(dest)
    finally:
        if stage.exists() and safe(stage).parent==safe(d) and stage.name.startswith('analytics-'):shutil.rmtree(stage)
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,default=Path(os.environ.get('CODEX_HOME',Path.home()/'.codex'))/'packages/native')
    ap.add_argument('--cache',type=Path);ap.add_argument('--offline',action='store_true');ap.add_argument('--verify',action='store_true')
    q=ap.parse_args();print(json.dumps(install(q.root,q.cache,q.offline,q.verify),ensure_ascii=False))
