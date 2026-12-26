"""Resolve the exact bytes used in the previous release, keeping a single copy of unchanged files."""
from pathlib import Path, PurePosixPath
import hashlib
ROOT=Path(__file__).resolve().parents[1]
ENGINE,=(ROOT/'plugins/native-code-mode/native-releases').iterdir()
PREVIOUS='native-2534e2d1d1263386'

def archive_key(name):
    return 'prior-117-'+hashlib.sha256(name.encode('utf8')).hexdigest()[:24]+'.txt'

def prior(name):
    p=PurePosixPath(name)
    if p.as_posix()!=name or p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name:
        raise ValueError('Некорректный путь в описи 1.0.17')
    old=ROOT/'evidence'/archive_key(name)
    f=old if old.is_file() else ROOT/name.replace(PREVIOUS,ENGINE.name)
    if f.resolve()!=f or not f.is_relative_to(ROOT):raise ValueError(name)
    return f
