"""Build the independent MCP Python client for acceptance only."""
from pathlib import Path
import os,sys,shutil,subprocess,re
root=Path(__file__).resolve().parents[1]
env=root/'work/client-v1'
uv=shutil.which("uv.exe")
if not uv:raise RuntimeError('uv is required by this test installer')
def run(*args):
    subprocess.run(args,cwd=root,check=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=140)
if not (env/'Scripts/python.exe').exists():
    run(uv,'venv','--no-project','--no-python-downloads','--python',sys._base_executable,env)
py=env/'Scripts/python.exe'
lock=root/'tests/client-requirements.txt'
if lock.is_file() and b'\x1b' in lock.read_bytes():
    cleaned=re.sub(rb'\x1b\[[\d;]*m',b'',lock.read_bytes()).replace(b'\r\n',b'\n')
    if not all(re.fullmatch(rb'[\w.-]+==[\w.+-]+',l) for l in cleaned.splitlines()): raise RuntimeError('Invalid package pin')
    lock.write_bytes(cleaned)
what=['-r',lock] if lock.is_file() else ['mcp>=1.20,<2']
run(uv,'pip','install','--only-binary=:all:','--no-config','--python',py,'--default-index','https://pypi.org/simple',*what)
run(py,'-I','-B','-c',"import mcp,importlib.metadata as m;from mcp.client.stdio import stdio_client;print(m.version('mcp'))")
if not lock.is_file():
    result=subprocess.check_output([uv,'--color','never','pip','freeze','--python',py],cwd=root).replace(b'\r\n',b'\n')
    if not all(re.fullmatch(rb'[\w.-]+==[\w.+-]+',l) for l in result.splitlines()):raise RuntimeError('Expected only exact package pins')
    lock.write_bytes(result)
