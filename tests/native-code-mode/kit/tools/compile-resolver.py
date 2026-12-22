"""Build-time only. End users do not need a Rust compiler."""
import hashlib, os, shutil, subprocess
from pathlib import Path
base = Path(__file__).resolve().parents[1]
src = Path(__file__).with_name('resolve-codex.rs')
binary = base/'build/native-codex-package.exe'
binary.parent.mkdir(exist_ok=True)
rustc = shutil.which('rustc.exe') or Path.home()/'.rustup/toolchains/stable-x86_64-pc-windows-msvc/bin/rustc.exe'
roots = [Path(os.environ[name]) for name in ('ProgramFiles','ProgramFiles(x86)') if name in os.environ]
libs = [f.parent for root in roots for f in (root/'Microsoft Visual Studio').glob('*/*/VC/Tools/MSVC/*/lib/x64/msvcrt.lib')]
extra = ['-L', 'native='+str(max(libs,key=lambda f: f.parents[1].name))] if libs else []
build = subprocess.run([rustc,src,*extra,'--edition=2021','-C','opt-level=s','-C','panic=abort','-C','strip=debuginfo',
                '-C','link-arg=/Brepro','--remap-path-prefix',str(base)+'=/native','--remap-path-prefix',
                str(Path.home())+'=/home/build','-o',binary], cwd=base,stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
if build.returncode:
    print(build.stdout.decode('utf-8','replace')[-1250:])
    raise SystemExit(build.returncode)
raw=binary.read_bytes()
assert str(Path.home()).lower().encode() not in raw.lower()
assert str(Path.home()).replace('\\','/').lower().encode() not in raw.lower()
print(hashlib.sha256(raw).hexdigest())
print(subprocess.check_output([binary],text=True).strip())
