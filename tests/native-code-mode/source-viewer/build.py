"""Автономный просмотрщик журнала. Читает только проверенные библиотеки выпуска."""
from pathlib import Path
from base64 import b64encode
from hashlib import sha256
import json, re, sys

HERE = Path(__file__).resolve().parent
def compile_viewer(template, bundle, inventory):
    code = template.read_text(encoding="utf-8-sig")
    libs = []
    integrity = json.loads(inventory.read_bytes())
    for name in ("highlight-license.txt", "highlight.min.js", "highlight-powershell.min.js"):
        files = list((bundle / "plugins/native-code-mode/native-releases").glob("*/" + name))
        if len(files) != 1:
            raise ValueError("Неоднозначный состав выпуска для " + name)
        f = files[0]
        raw = f.read_bytes()
        if sha256(raw).hexdigest() != integrity[f.relative_to(bundle).as_posix()]:
            raise ValueError("Не совпала контрольная сумма " + name)
        body = raw.decode('utf-8-sig').replace('\r\n','\n').replace('\r','\n')
        if "</script" in body.lower():
            raise ValueError("Встроить библиотеку в HTML нельзя")
        attrs = ' type="text/plain" id="highlight-license"' if name.endswith(".txt") else ""
        libs.append("<script" + attrs + ">" + body + "</script>")
    if code.count("<!-- SYNTAX_LIBRARIES -->") != 1 or code.count("script-src 'unsafe-inline'") != 1:
        raise ValueError("Изменился шаблон")
    code = code.replace("<!-- SYNTAX_LIBRARIES -->", "\n".join(libs))
    scripts = re.findall(r'<script>(.*?)</script>', code, re.S)
    if len(scripts) != 3:
        raise ValueError("Неверное число исполняемых блоков")
    pins = ["'sha256-" + b64encode(sha256(js.encode()).digest()).decode() + "'" for js in scripts]
    return code.replace("script-src 'unsafe-inline'", "script-src " + " ".join(pins)).encode()

def install(out, raw):
    out.parent.mkdir(exist_ok=True, parents=True)
    if out.exists() and out.read_bytes() != raw:
        raise ValueError("Есть другой вариант, требуется новый путь")
    if not out.exists():
        with out.open("xb") as f:
            f.write(raw)
    if out.read_bytes() != raw:
        raise OSError("Файл записался не полностью")
    print(out.name, len(raw), sha256(raw).hexdigest())

if __name__ == "__main__":
    package = HERE.parent
    repository = package.parents[1]
    built = compile_viewer(HERE / "template.html.in", repository, package / "kit/inventory.json")
    if not sys.argv[1:]:
        output = package / "kit/docs/source-viewer.html"
        if output.read_bytes() != built:
            raise ValueError("Автономный HTML не совпадает с исходниками")
        print("Файл проверен", len(built), sha256(built).hexdigest())
    elif len(sys.argv) == 2:
        install(Path(sys.argv[1]), built)
    else:
        raise SystemExit("Укажите путь новой копии или опустите аргумент для сверки")
