"""Integration test for the two Windows bootstrap programs. Never uses the user's profile."""
from pathlib import Path
import json, os, sys, shutil, subprocess, tempfile, re
sys.dont_write_bytecode = True
KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT / 'plugins' / 'native-code-mode'))
import prepare
JS = """
import {pathToFileURL} from 'node:url';
const [layout, binary, root] = process.argv.slice(1);
const {nativeHelper} = await import(pathToFileURL(layout));
try {
  console.log(JSON.stringify({selected:nativeHelper(binary,root)}));
} catch(e) {
  console.log(JSON.stringify({rejected:e.message}));
}
"""
def check(test, tag):
    if not __debug__ or os.name != 'nt':
        raise RuntimeError('Run the checks with assertions enabled on Windows.')
    assert re.fullmatch(r'[a-zA-Z0-9_-]+', tag)
    outfile = KIT / 'evidence' / ('helper-integrity-' + tag + '.json')
    assert not outfile.exists()
    source = prepare.RESOLVER.parent
    layout = source / 'native-package-layout.mjs'
    node = Path(test).resolve(strict=True) if test else Path(shutil.which('node')).resolve(strict=True)
    def choose(binary, root):
        reply = subprocess.run([node,'--input-type=module','--eval',JS,layout,binary,root],
                               check=True, timeout=10, stdout=subprocess.PIPE)
        return json.loads(reply.stdout)
    work = KIT / 'work'
    work.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='h-',dir=work)).resolve()
    assert root.parent == work.resolve()
    rows = []
    # Exercise UTF-16 counting independently of Python len and keep components below MAX_PATH.
    nested = root / 'путь-🧰'
    while prepare.path_units(nested)<240:
        nested /= 'Контроль-0123456789'
    nested.mkdir(parents=True)
    normal = prepare.resolve_tools()
    for src,dest,h in prepare.host_files(root/'p/packages/native'):
        binary = nested / src.name
        shutil.copyfile(src, binary)
        assert prepare.digest(binary)==h and prepare.path_units(binary)>252
        if src == prepare.RESOLVER:
            saved=prepare.RESOLVER
            try:
                prepare.RESOLVER=binary
                assert prepare.resolve_tools()==normal
            finally:
                prepare.RESOLVER=saved
        assert 'подготовленный профиль' in choose(binary, '')['rejected']
        assert 'Слишком длинный путь' in choose(binary, nested)['rejected']
        try:
            prepare.prepare_hosts(nested)
        except ValueError as e:
            assert 'Слишком длинный путь' in str(e)
        else: raise AssertionError('overlong profile accepted')
        for mode in ('clean','missing','changed','sidecar','hardlink'):
            pk = root/(src.stem[-3:]+'-'+mode)/'packages/native'
            prepare.prepare_hosts(pk)
            target = next(t for s,t,_ in prepare.host_files(pk) if s==src)
            stamp=target.stat().st_mtime_ns
            if mode=='missing': target.rename(pk/'missing.exe')
            if mode=='changed':
                with target.open('r+b') as fh:
                    first=fh.read(1)
                    fh.seek(0)
                    fh.write(bytes([first[0]^1]))
            if mode=='sidecar': target.with_suffix('.exe.config').write_text('fixture', encoding='ascii')
            if mode=='hardlink': os.link(target,pk/'linked.exe')
            def snapshot():
                return {p.relative_to(pk):prepare.digest(p) for p in pk.rglob('*') if p.is_file()}
            before=snapshot()
            try: prepare.prepare_hosts(pk)
            except ValueError as e:
                assert 'Нельзя подтвердить файл' in str(e)
                installer=False
            else: installer=True
            result=choose(binary,pk)
            assert snapshot()==before
            if mode=='clean':
                assert Path(result['selected'])==target and stamp==target.stat().st_mtime_ns
                assert prepare.digest(target)==h
            else: assert 'Не удалось проверить программу' in result['rejected']
            assert installer==('selected' in result)==(mode=='clean')
            rows.append(dict(binary=src.name,case=mode,installer=installer,
                             bridge='selected' in result,unchanged=True,sha256=h,
                             sourceUnits=prepare.path_units(binary),helperUnits=prepare.path_units(target)))
    assert len(rows)==10
    doc=dict(accepted=True,resolver=True,limits=True,rows=rows)
    with outfile.open('x',encoding='utf-8')as out: json.dump(doc,out,indent=2)
    print('Verified both helpers, first and repeated preparation, resolution and all rejected states.')
if __name__=='__main__': check(sys.argv[2] if len(sys.argv)>2 else None, sys.argv[1])
