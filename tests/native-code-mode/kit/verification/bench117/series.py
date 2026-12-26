"""Balanced, resumable Native stdio series. No model, user data or external host."""
from pathlib import Path
import argparse,sys,subprocess,hashlib,json,time,os,re
sys.dont_write_bytecode=True
R=Path(__file__).resolve().parent
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
hashes={'old':'8ae7bce1e0088382a5706946d15652b092250b4785639d421b9e741f6b9024ca','new':'8581acb3fa78b9ab1869d771c2f033662b508c2d836e6bd121dbeb7863f25e20'}
def verify(p,h):
    p=p.resolve(strict=True)
    assert sha(p/'inventory.json')==h
    for name,digest in load(p/'inventory.json').items():
        assert (p/name).resolve().is_relative_to(p) and sha(p/name)==digest,name
    return p/'plugins/native-code-mode'
def main():
    ap=argparse.ArgumentParser()
    for x in ('old','new','output'):ap.add_argument('--'+x,type=Path,required=True)
    ap.add_argument('--first',type=int,default=1)
    ap.add_argument('--last',type=int,default=20)
    ap.add_argument('--pilot',action='store_true')
    a=ap.parse_args()
    assert __debug__ and 1<=a.first<=a.last<=20 and os.name=='nt'
    plugins={n:verify(getattr(a,n),h)for n,h in hashes.items()}
    out=a.output.resolve()
    assert not any(out.is_relative_to(p) for p in plugins.values())
    out.mkdir(exist_ok=True,parents=True)
    for i in ([0] if a.pilot else range(a.first,a.last+1)):
        for side in (('new','old') if i%2==0 else ('old','new')):
            steps=1024 if i else 96
            name=f'{side}{i:02}'
            data=out/f'long-{name}.json'
            log=out/f'{name}.log'
            if not data.exists():
                assert not log.exists(),f'Unfinished attempt, inspect {log.name}'
                start=time.perf_counter()
                with log.open('xb')as stream:
                    cp=subprocess.run([sys.executable,'-B','-X','utf8',R/'sample.py',str(steps),name,plugins[side],out],
                         stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,timeout=160,
                         creationflags=subprocess.CREATE_NO_WINDOW,shell=False,cwd=out)
                if cp.returncode:raise RuntimeError(log.read_text('utf8')[-740:])
            stats=load(data)
            assert stats['ok']and stats['unique']==4*(steps+1) and stats['code']==sha(R/'sample.py')
            assert stats['version']==('1.0.16' if side=='old' else '1.0.17') and stats['entry']==sha(plugins[side]/'server.mjs')
            print(name,round(stats['elapsed']),stats['requests'],round(max(m['peakRss']for m in stats['memory'])/(1024**2)),flush=True)
if __name__=='__main__':main()
