"""Use one verified Bun runtime in an isolated test profile, without copying the executable."""
from contextlib import contextmanager
import os, hashlib, re
from pathlib import Path
import bench as b
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
@contextmanager
def runtime():
    v=b.js(b.H/'packages/native/runtimes.json')['bunVersion']
    assert re.fullmatch(r'\d+\.\d+\.\d+',v)
    rel=Path('packages/native/toolchains/bun')/v/'bun.exe'
    staged=b.B.parent/'profile-staging'/rel
    src=staged if staged.is_file() else b.H/rel
    dest=b.HOME/rel
    assert src.resolve(strict=True)==src and dest.resolve()==dest and b.B in dest.parents
    expected=digest(b.H/rel)
    assert digest(src)==expected
    dest.parent.mkdir(parents=True,exist_ok=True)
    assert not dest.exists()
    os.link(src,dest)
    try:
        assert os.path.samefile(src,dest)
        yield dict(version=v,sha256=expected)
    finally:
        if dest.is_file() and os.path.samefile(src,dest):dest.unlink()
        assert not dest.exists() and expected==digest(src)
