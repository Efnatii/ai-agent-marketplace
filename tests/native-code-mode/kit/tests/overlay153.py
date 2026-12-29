"""Create one private, incompatible version only inside an isolated test environment."""
from contextlib import contextmanager
import io,tarfile,hashlib,json
from pathlib import Path

def local_archive(home, work):
    assert home.resolve(strict=True)==home and home.name=='isolated-mcp'
    assert work.resolve(strict=True)==work and not (home/'auth.json').exists()
    assert json.loads((home/'native-agent-profile.json').read_bytes())=={'policy':'workspace-read-v1'}
    assert not (home/'packages/native/bun/node_modules/decimal.js').exists()
    meta=dict(name='decimal.js', version='91.0.0', description='test double only', main='index.js', type='module')
    lib='export class Decimal { toFixed() { return "private" } }\n'
    f=work/'private-91.0.0.tgz'
    with tarfile.open(f,'x:gz') as stream:
        for name,s in [('package.json',json.dumps(meta)),('index.js',lib)]:
            item=tarfile.TarInfo('package/'+name)
            body=s.encode()
            item.size=len(body)
            stream.addfile(item,io.BytesIO(body))
    return f, hashlib.sha256(lib.encode()).hexdigest()
