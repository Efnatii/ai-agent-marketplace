"""Optional, local test. Runs the bundled arithmetic examples, never reads chat code."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from time import monotonic

sys.dont_write_bytecode = True
tests = Path(__file__).resolve().parent
engine, = (tests.parent / 'plugins/native-code-mode/native-releases').glob('native-*')
sys.path.insert(0, str(engine))
from native_lab import execute
from native_lab.languages import close_cs


def invoke(*cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       stdin=subprocess.DEVNULL, timeout=45, shell=False,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if p.returncode:
        raise RuntimeError(p.stderr.decode('utf8', 'replace')[-480:])
    return p.stdout.decode('utf8', 'replace')


def evaluate(root, language, code):
    if language == 'sql':
        with sqlite3.connect(':memory:') as db:
            return str(db.execute(code).fetchone()[0])
    if language == 'node':
        return invoke(shutil.which('node'), '--input-type=module', '-e', code)
    if language == 'python':
        return invoke(sys.executable, '-IB', '-c', code)
    if language == 'powershell':
        ps = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        return invoke(ps, '-NoProfile', '-NonInteractive', '-Command', code)
    if language == 'typescript':
        bun = root / 'toolchains/bun/1.4.4/bun.exe'
        return invoke(bun if bun.is_file() else shutil.which('bun'), '-e', code)
    ctx = dict(toolsRoot=str(root), policy='lab', chat='test139', session='display',
               op='language', language=language, code=code)
    v = execute(ctx, dict(seconds=130 if language == 'matlab' else 60, fresh=True))
    if v['exit_code']:
        raise RuntimeError(v['stderr'][-430:])
    return v['stdout']


def main(root, receipt):
    module = (engine / 'native-raw-view.mjs').as_uri()
    data = (tests / 'display-input-139.mjs').as_uri()
    script = ("import {layoutSource} from " + json.dumps(module) +
              ";import {samples} from " + json.dumps(data) +
              ";console.log(JSON.stringify(Object.entries(samples).map("
              "([lang,s])=>[lang,s,layoutSource(s,lang).text])));")
    rows = json.loads(invoke(shutil.which('node'), '--input-type=module', '-e', script))
    assert len(rows) == 15 and all(s != display for lang, s, display in rows)
    receipt.mkdir(exist_ok=True)
    success = True
    for lang, raw, display in rows:
        dest = receipt / (lang + '.json')
        if dest.exists():
            prev = json.loads(dest.read_text('utf8'))
            assert prev['ok'] and [v['code'] for v in prev['results']] == [raw, display]
            continue
        arr = []
        for code in (raw, display):
            row = {'code': code, 'sha256': hashlib.sha256(code.encode()).hexdigest()}
            arr.append(row)
            start = monotonic()
            try:
                row['out'] = evaluate(root, lang, code).strip()
            except Exception as exc:
                row['error'] = str(exc)[-480:]
            finally:
                if lang == 'csharp':
                    close_cs()
                row['ms'] = round((monotonic() - start) * 1000, 2)
        # Node and Bun honour the host's FORCE_COLOR. Keep the raw output
        # and require exact equality first, even for the terminal colours.
        ok = (arr[0].get('out') == arr[1].get('out') and
              all(re.sub(r'\x1b\[[0-9;]*m', '', r.get('out', '')) == '42' for r in arr))
        success &= ok
        with dest.open('x', encoding='utf8') as f:
            json.dump({'language': lang, 'ok': ok, 'results': arr}, f, ensure_ascii=False, indent=2)
        print(lang, 'OK' if ok else str(arr)[:350], flush=True)
    assert success


if __name__ == '__main__':
    main(*(Path(p).resolve() for p in sys.argv[1:]))
