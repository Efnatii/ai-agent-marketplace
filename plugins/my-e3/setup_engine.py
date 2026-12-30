"""Pinned project environment. This command is never called by the MCP tools."""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import venv

HERE = Path(__file__).resolve().parent
LOCK = HERE / 'requirements.lock'
FINGERPRINT = hashlib.sha256(LOCK.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
ENGINE = 'my-e3-cp312-' + FINGERPRINT[:12]
EXPECTED = dict(x.split()[0].split('==') for x in LOCK.read_text(encoding='utf8').splitlines()
                if x and not x.startswith('#'))


def target():
    root = Path(os.environ.get('MY_E3_RUNTIME') or
                Path(os.environ.get('LOCALAPPDATA') or Path.home()/'.local'/'share')/'MyE3'/'runtime')
    if not root.is_absolute():
        raise ValueError('MY_E3_RUNTIME должен быть абсолютным путём')
    return root / ENGINE


def interpreter():
    return target()/('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def versions():
    found = {}
    for name in EXPECTED:
        try:
            found[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            found[name] = None
    return found


def ready():
    return sys.version_info[:2] == (3,12) and EXPECTED == versions()


def child_env():
    env = dict(os.environ)
    for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
        env[key] = '1'
    return env


def check():
    if not ready():
        raise SystemExit('Проверьте Python 3.12 и версии библиотек по requirements.lock')
    import networkx as nx
    import numpy as np
    from scipy.optimize import milp, Bounds, LinearConstraint
    import simpy
    import z3
    from openpyxl import load_workbook
    from openpyxl.xml import DEFUSEDXML
    if not DEFUSEDXML:
        raise SystemExit('Для чтения книг включите defusedxml в openpyxl')
    res = milp([1.,1.], integrality=[1,1], bounds=Bounds(0,1),
               constraints=LinearConstraint([1.,1.],2,2))
    solver = z3.Solver()
    x = z3.Bool('X')
    solver.add(x,z3.Not(x))
    env = simpy.Environment()
    env.run(until=env.timeout(17))
    if not (res.success and np.allclose(res.x,[1,1]) and solver.check()==z3.unsat and env.now==17
            and list(nx.topological_sort(nx.DiGraph([(1,2)])))==[1,2]):
        raise SystemExit('Контрольные задачи решателей не пройдены')
    print(json.dumps({'ok':True,'python':sys.version.split()[0],'packages':versions(),
                      'lock_sha256':FINGERPRINT},ensure_ascii=False))


def run():
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group()
    action.add_argument('--check',action='store_true')
    action.add_argument('--install',action='store_true')
    action.add_argument('--_smoke',action='store_true',help=argparse.SUPPRESS)
    p.add_argument('--wheels',type=Path,help='Папка локальных колёс для установки без сети')
    args=p.parse_args()
    if args._smoke:
        return check()
    py = interpreter()
    if args.install:
        if os.name!='nt' or sys.version_info[:2]!=(3,12) or sys.maxsize<2**32:
            raise SystemExit('Для этой версии нужен CPython 3.12 x64 на Windows.')
        env=target()
        if env.is_symlink() or env.is_junction():
            raise SystemExit('Установка по ссылке запрещена')
        if env.exists():
            if not (env/'pyvenv.cfg').is_file() or not py.is_file():
                raise SystemExit('Занятый каталог. Задайте другую папку MY_E3_RUNTIME.')
        else:
            venv.EnvBuilder(with_pip=True).create(env)
        opts = ['--no-index','--find-links',str(args.wheels.resolve(strict=True))] if args.wheels else [
            '--index-url','https://pypi.org/simple','--timeout','40','--retries','3']
        cmd=[str(py),'-I','-B','-m','pip','--isolated','--disable-pip-version-check',
             'install','--no-input','--no-deps','--only-binary=:all:','--require-hashes',
             '--no-compile','--no-cache-dir',*opts,'-r',str(LOCK)]
        subprocess.run(cmd,check=True,env=child_env())
        subprocess.run([str(py),'-I','-m','pip','--isolated','check'],check=True,env=child_env())
    if not py.is_file():
        if ready():
            return check()
        raise SystemExit('Запустите py -3.12 -I setup_engine.py --install в папке my-e3.')
    subprocess.run([str(py),'-I','-B','-X','utf8',str(Path(__file__).resolve()),'--_smoke'],
                   check=True,env=child_env())


if __name__ == '__main__':
    run()
