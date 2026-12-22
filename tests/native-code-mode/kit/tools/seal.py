"""Create the release file index. Keys are portable paths. Never scan test directories."""
from pathlib import Path
import json, hashlib, re
base=Path(__file__).resolve().parents[1]
def write():
    locations=[base/'.agents/plugins/marketplace.json',base/'plugins/native-code-mode']
    files={}
    for entry in locations:
        for f in ([entry] if entry.is_file() else sorted(entry.rglob('*'))):
            if f.is_symlink() or getattr(f,'is_junction',lambda:False)():raise ValueError(f)
            if f.is_dir():continue
            if f.suffix.lower() in ['.pyc','.log','.pdb','.sqlite','.db'] or f.name in ['runtimes.json','auth.json','config.toml','.env'] or '__pycache__' in f.parts: raise ValueError(f)
            data=f.read_bytes()
            if re.search(rb'(?:[a-z]:[/\\]+Users[/\\]+[^\s<>/\\]+[/\\]|sk-[A-Za-z0-9_-]{20,}|Bearer [A-Za-z0-9_-]{20,})',data,re.I):
                raise ValueError('Possible local information in '+str(f))
            rel=f.relative_to(base).as_posix()
            if rel.lower() in {k.lower() for k in files}:raise ValueError(rel)
            files[rel]=hashlib.sha256(data).hexdigest()
    result=base/'inventory.json'
    result.write_text(json.dumps(files,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
    print(len(files),'проверенных файлов',hashlib.sha256(result.read_bytes()).hexdigest())
if __name__=='__main__':write()
