"""Shared data checks and deterministic serialization. Inputs are data only."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import math
import os
import re

ROOT = Path(__file__).resolve().parent.parent


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def ensure(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(x):
    return sha256(canonical(x).encode('utf-8')).hexdigest()


def _unique(pairs):
    out = {}
    for key, val in pairs:
        ensure(key not in out, 'Повтор ключа JSON ' + key[:50])
        out[key] = val
    return out


def _nan(_):
    raise ValueError('Недопустимая запись числа')


def loads(blob):
    return json.loads(blob, object_pairs_hook=_unique, parse_constant=_nan)


def fields(x, required=(), optional=()):
    ensure(type(x) is dict, 'Нужен объект с именованными полями')
    extra = set(x) - set(required) - set(optional)
    missing = set(required) - set(x)
    ensure(not extra, 'Недопустимые поля ' + ', '.join(sorted(str(k) for k in extra))[:180])
    ensure(not missing, 'Обязательные поля ' + ', '.join(sorted(missing))[:180])
    return x


def number(x, lo, hi, whole=False):
    ensure(type(x) in ((int,) if whole else (int,float)) and lo <= x <= hi and math.isfinite(x),
           f'Значение вне диапазона {lo}…{hi}' + (' или не целое' if whole else ''))
    return x


def integer(x, lo=1, hi=2**31-1):
    return number(x,lo,hi,True)


def string(x, length=120, blank=False):
    ensure(type(x) is str and len(x)<=length and (blank or x.strip())
           and all(c in '\r\n\t' or ord(c)>=32 for c in x),f'Нужен текст длиной до {length} знаков')
    x.encode('utf8')
    return x


def symbol(x):
    ensure(re.fullmatch(r'[A-Z][A-Z0-9_]{0,15}',string(x,16)), 'Имя сигнала должно состоять из A…Z, цифр и _')
    return x


def rid(x):
    ensure(re.fullmatch(r'[A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9._-]{0,71}',string(x,72)),
           'Проверьте ID основания или сценария')
    return x


def sequence(xs, maxlen=256, empty=False):
    ensure(type(xs) is list and (empty or len(xs)>0) and len(xs)<=maxlen, f'Нужен список до {maxlen} элементов')
    return xs


def unique(xs, maxlen=256, empty=False):
    for v in sequence(xs,maxlen,empty):
        string(v)
    ensure(len(xs)==len(set(xs)),'Повтор в списке')
    return xs


def pick(x, allowed):
    ensure(isinstance(x,str) and x in allowed,'Недопустимое значение. Варианты ' + ', '.join(sorted(allowed)))
    return x


def allowed(xs, valid, empty=False):
    for x in unique(xs,256,empty):
        pick(x,valid)
    return xs


def home():
    folder=Path(os.environ.get('MY_E3_HOME') or Path.home()/'Documents'/'MY E3')
    ensure(folder.is_absolute(),'MY_E3_HOME должен быть абсолютным каталогом')
    ensure(not folder.is_symlink() and not folder.is_junction(),'Недопустимая ссылка на каталог проектов')
    return folder.resolve()


def stem(name):
    name=string(name,88)
    if name.lower().endswith('.my_e3'):
        name=name[:-6]
    ensure(re.fullmatch(r'[A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9 _.-]{0,71}',name)
           and name[-1] not in '. ' and '..' not in name
           and not re.match(r'^(CON|AUX|NUL|PRN|LPT\d|COM\d)(\.|$)',name,re.I),
           'Имя проекта до 72 знаков. Начните с буквы или цифры. Допустимы русские и латинские буквы, цифры, пробел, дефис, точка и подчёркивание. Исключите пути и системные имена.')
    return name


def pathof(name):
    folder=home()
    p=folder/(stem(name)+'.my_e3')
    ensure(p.resolve().parent==folder and not p.is_symlink() and not p.is_junction(),'Недопустимый путь проекта')
    if p.exists():
        stat=p.stat()
        # SQLite grows when a build commits. Bound records in storage._open,
        # never lock the owner out of the file that just crossed 2 GiB.
        ensure(p.is_file() and stat.st_nlink==1,'Неподдерживаемый файл проекта')
    return p


def projects():
    folder=home()
    paths=[]
    if folder.is_dir():
        paths=[p.name for p in folder.glob('*.my_e3') if p.is_file() and not p.is_symlink()]
    return dict(directory=str(folder),projects=sorted(paths))


def export_file(path,content):
    ensure(path.parent.resolve()==home() and path.suffix=='.html' and not path.is_symlink(),
           'Отчёт можно сохранить только рядом с проектом')
    if not path.exists():
        with path.open('xb') as dest:
            dest.write(content)
    ensure(path.stat().st_nlink==1 and path.read_bytes()==content,'В отчёте обнаружена посторонняя правка')
    return str(path)
