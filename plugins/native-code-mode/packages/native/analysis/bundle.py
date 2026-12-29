"""Prepare only requested dependencies for an existing Native profile. Network is opt-in."""
from __future__ import annotations
import argparse
import concurrent.futures
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import urllib.request
from uuid import uuid4

sys.dont_write_bytecode = True
from document_layer import install_documents
import layers
from layers import file_hash, physical, require

HERE = Path(__file__).resolve().parent
LOCK = HERE / "analysis.lock.json"
COMPONENTS = ("python", "documents", "engineering", "semantic", "node", "bun", "powershell")
# Selected wheels come from this same frozen inventory. Additional readers do not
# opt a clean client into OCR models, CAD packages or a separate package registry.
LIGHT = {
    "tables": frozenset("duckdb et-xmlfile numpy openpyxl pyarrow".split()),
    "readers": frozenset((
        "beautifulsoup4 et-xmlfile flatbuffers lxml networkx numpy onnxruntime openpyxl packaging pillow "
        "protobuf psutil pymupdf pymupdf-layout pymupdf4llm pypdf python-docx pyyaml soupsieve tabulate typing-extensions"
    ).split()),
}
COMMANDS = ("plan", "install", "verify", "rollback")
DOC_MODEL = "models/fastembed/models--Qdrant--paraphrase-multilingual-MiniLM-L12-v2-onnx-Q"
MANAGER = HERE.parent / "packages.mjs"


def read(path):
    return json.loads(physical(path).read_text("utf-8-sig"))


def communicate(args, cwd, timeout=180, clean_npm=False):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(
        ("NODE_", "PIP_", "NPM_", "PYTHON", "BUN_", "CODEX_", "ELECTRON_", "OPENAI_", "MCP_"))}
    if clean_npm:
        env={k:v for k,v in env.items()if k.upper() in
             ("PATH","PATHEXT","SYSTEMDRIVE","SYSTEMROOT","TEMP","TMP","WINDIR","USERPROFILE","APPDATA","LOCALAPPDATA","COMSPEC")}
    run=subprocess.run([str(x) for x in args],cwd=physical(cwd),env=env,shell=False,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=timeout,
        capture_output=True,stdin=subprocess.DEVNULL)
    if run.returncode:
        text=(run.stderr or run.stdout).decode("utf8","replace")
        # Do not include registry credentials or unrelated environment variables.
        text=re.sub(r"https?://[^/\s]+@", "https://",text)
        raise RuntimeError(f"{Path(args[0]).name} • код {run.returncode} • {text[-550:]}")
    return run.stdout.decode("utf-8-sig","replace")


def profile(manager):
    require(manager.is_absolute() and physical(manager).name=="packages.mjs","Нужен абсолютный путь к packages.mjs")
    root=manager.parent
    require(root.name=="native" and root.parent.name=="packages" and file_hash(manager)==file_hash(MANAGER),
            "Используйте установщик, который вернул catalog.manager")
    cfg=read(root/"runtimes.json")
    require(cfg.get("schemaVersion")==1,"Нужен подготовленный профиль Native")
    for key in ["node","npm","powershell"]:
        f=physical(Path(cfg[key]))
        require(f.is_file(),"Среда не найдена "+key)
    return root,cfg


def python_versions(root):
    py=physical(root/"python/Scripts/python.exe")
    source="""import json,re,sys,struct
from importlib.metadata import distributions
normal = lambda s: re.sub('[-_.]+','-',s.lower())
print(json.dumps([list(sys.version_info[:2]),struct.calcsize('P'),sys.platform,
   [[normal(d.name),d.version]for d in distributions() if d.name]],ensure_ascii=True))"""
    version,width,platform,dist=json.loads(communicate([py,"-I","-B","-c",source],root))
    require(version==[3,12] and width==8 and platform=="win32","Колёса проверены для 64-битного Python 3.12 на Windows")
    require(len(dict(dist))==len(dist),"Проверьте совпадения имён в Python до подключения дополнительных пакетов")
    return dict(dist)


def selections(parts):
    names=set(parts)
    require(names and names<=set(COMPONENTS)|set(LIGHT)|{"all"},"Неизвестная среда")
    if "all" in names:
        names=set(COMPONENTS)
    if names.intersection(["documents","engineering","semantic"]):
        names.add("python")
    if "semantic" in names:
        names.add("documents")
    if "python" in names:
        names.difference_update(LIGHT)
    return sorted(names)


def check_npm(lock):
    for name,expected in lock["npm"]["sha256"].items():
        require(name in ("package.json","package-lock.json") and file_hash(HERE/(name+".lock"))==expected,"Изменилась опись npm")
    entries=read(HERE/"package-lock.json.lock")["packages"]
    for path,v in entries.items():
        if not path:
            continue
        u=urlsplit(v["resolved"])
        require(u.scheme=="https" and u.netloc=="registry.npmjs.org" and not v.get("link") and
                re.fullmatch(r"sha512-[A-Za-z0-9+/=]+",v["integrity"]),"Неожиданный источник npm")


def plan(root,lock,parts):
    parts=selections(parts)
    todo=dict(parts=parts,python={},npm=[],powershell=[],models=[],warnings=[],payload_bytes=0)
    chosen=set().union(*(LIGHT[k] for k in parts if k in LIGHT))
    if "python" in parts or chosen:
        require(chosen<=set(lock["python"]),"Неполная опись минимального набора")
        current=python_versions(root)
        for key,x in lock["python"].items():
            if chosen and key not in chosen:
                continue
            if x["layer"] not in ("foundation","analysis") and x["layer"] not in parts:
                continue
            if "warnings" in x:
                todo["warnings"].append({"package":key,"version":x["version"],"advisories":x["warnings"]})
            if key in current:
                require(current[key]==x["version"],f"Другая версия {key} · {current[key]}. Оставлена без изменений")
            else:
                todo["python"].setdefault(x["layer"],[]).append(key)
                todo["payload_bytes"]+=x["size"]
        if "documents" in parts:
            item=lock["models"]["ocr"]
            key="documents-"+file_hash(HERE/"native_documents.py")[:16]
            marker=physical(root/"python/Lib/site-packages/native-documents.pth")
            if "native-documents" not in current:
                require(not marker.exists(),"Неизвестный указатель на документы")
                todo["models"].append("ocr")
                todo["payload_bytes"]+=item["size"]
            else:
                dest=physical(root/"python/NativePacks"/key)
                require(marker.read_text("ascii")=="../../NativePacks/"+key+"\n" and
                        file_hash(physical(dest/"ru-ocr.onnx"))==item["sha256"] and
                        file_hash(physical(dest/"native_documents.py"))==file_hash(HERE/"native_documents.py"),
                        "Существует другой модуль чтения документов")
        if "semantic" in parts:
            m=lock["models"]["semantic"]
            data=physical(root/DOC_MODEL)
            if not data.exists():
                todo["models"].append("semantic")
                todo["payload_bytes"]+=sum(x["size"]for x in m["files"].values())
            else:
                for name,row in m["files"].items():
                    require(file_hash(physical(data/"snapshots"/m["revision"]/name))==row["sha256"],"Другая копия модели поиска")
    targets = [lang for lang in ("node","bun") if lang in parts]
    if targets:
        check_npm(lock)
        shared = physical(root/layers.COMMON_JS)
        for lang in ([layers.COMMON_JS] if shared.exists() else targets):
            path=physical(root/lang)
            store=physical(path/"node_modules")
            if lang == layers.COMMON_JS or any(physical(path/k).exists() for k in lock["npm"]["sha256"]) or (store.is_dir() and any(store.iterdir())):
                require(all(physical(path/f).is_file() and file_hash(path/f)==h for f,h in lock["npm"]["sha256"].items()),
                        f"В {lang} уже есть другие библиотеки. Содержимое сохранено")
                for name,v in read(path/"package.json")["dependencies"].items():
                    require(read(physical(store/name/"package.json"))["version"]==v,"Изменена версия "+name)
                    if lang == layers.COMMON_JS:
                        for runtime in targets:
                            own = physical(root/runtime/"node_modules"/name)
                            if own.exists():
                                require(read(physical(own/"package.json"))["version"] == v,
                                        f"Отдельная версия {runtime}/{name} имеет приоритет. Установка не изменена")
            else:
                todo["npm"].append(lang)
        if set(todo["npm"]) == {"node","bun"}:
            todo["npm"] = [layers.COMMON_JS]
        if shared.exists() or layers.COMMON_JS in todo["npm"]:
            todo["shared_js"] = layers.COMMON_JS
        elif len(targets)==2 and not todo["npm"]:
            todo["warnings"].append("Найдены два ранее установленных набора npm. Оба сохранены.")
    if "powershell" in parts:
        for name,row in lock["powershell"].items():
            parent=physical(root/"powershell/Modules"/name)
            if not parent.exists():
                todo["powershell"].append(name)
                todo["payload_bytes"]+=row["size"]
            else:
                expected=physical(parent/row["version"]/(name+".psd1"))
                require(expected.is_file(),"Другая версия PowerShell "+name)
    return todo


def download(cache,item,fetch):
    name=item.get("filename",item.get("file"))
    require(name and re.fullmatch(r"[A-Za-z0-9+_][A-Za-z0-9_+.-]*",name) and
            ".." not in name and not Path(name).is_reserved(),"Неверное имя файла")
    p=physical(cache/name)
    if p.exists():
        require(p.stat().st_size==item["size"] and file_hash(p)==item["sha256"],f"Изменён файл в кэше {name}")
        return p
    require(fetch,f"В локальном кэше нет {name}. Для загрузки закреплённых зависимостей укажите --fetch")
    link=urlsplit(item["url"])
    require(link.scheme=="https" and link.netloc in
        ("files.pythonhosted.org","www.powershellgallery.com","www.modelscope.cn","huggingface.co"),
        "Источник отсутствует в списке реестров")
    transfer=cache/(name+"."+uuid4().hex+".part")
    try:
        request=urllib.request.Request(item["url"],headers={"User-Agent":"Native-library-installer/1.0","Accept-Encoding":"identity"})
        with urllib.request.urlopen(request,timeout=80)as remote, transfer.open("xb")as file:
            require(urlsplit(remote.geturl()).scheme=="https","Нужен защищённый канал реестра")
            n=0
            while data:=remote.read(1<<20):
                n+=len(data)
                require(n<=item["size"],"Загружено больше данных, чем указано в описи")
                file.write(data)
            require(n==item["size"],"Загрузка не завершена "+name)
        require(file_hash(transfer)==item["sha256"],"Хеш файла отличается "+name)
        transfer.rename(p)
        return p
    finally:
        if transfer.exists():
            transfer.unlink()


def prepare_python(root,temp,stage,cache,lock,todo):
    names=[]
    for layer,missing in todo["python"].items():
        data="".join(key+"=="+lock["python"][key]["version"]+" --hash=sha256:"+lock["python"][key]["sha256"]+"\n" for key in sorted(missing))
        file=temp/(layer+".txt")
        file.write_text(data,"ascii",newline="\n")
        key=layer+"-"+file_hash(file)[:16]
        folder="python/NativePacks/"+key
        pth="python/Lib/site-packages/native-"+key+".pth"
        dest=stage/folder
        communicate([root/"python/Scripts/python.exe","-I","-B","-m","pip","--isolated",
            "--disable-pip-version-check","install","--no-index","--no-input","--no-cache-dir","--no-compile",
            "--no-deps","--only-binary=:all:","--require-hashes","--find-links",cache,"--target",dest,"-r",file],temp,timeout=600)
        (stage/pth).parent.mkdir(parents=True,exist_ok=True)
        (stage/pth).write_text("../../NativePacks/"+key+"\n","ascii",newline="\n")
        names.extend((folder,pth))
    if "ocr" in todo["models"]:
        result=install_documents(stage/"python",cache/lock["models"]["ocr"]["file"])
        names.extend(("python/NativePacks/"+result["folder"],"python/Lib/site-packages/native-documents.pth"))
    if "semantic" in todo["models"]:
        m=lock["models"]["semantic"]
        require(re.fullmatch("[0-9a-f]{40}",m["revision"]),"Неизвестная ревизия модели")
        folder=stage/DOC_MODEL
        rev=folder/"snapshots"/m["revision"]
        rev.mkdir(exist_ok=False,parents=True)
        for name,info in m["files"].items():
            require(name==info["filename"],"Ошибка пути данных модели")
            shutil.copyfile(physical(cache/name),rev/name)
        (folder/"refs").mkdir()
        (folder/"refs/main").write_text(m["revision"],"ascii")
        names.append(DOC_MODEL)
    return names


def prepare_node(cfg,stage,cache,lock,lang,fetch):
    folder=stage/lang
    folder.mkdir(exist_ok=False,parents=True)
    for name in lock["npm"]["sha256"]:
        shutil.copyfile(HERE/(name+".lock"),folder/name)
    npm=Path(cfg["npm"])
    if npm.name.lower()=="npm.cmd":
        npm=npm.parent/"node_modules/npm/bin/npm-cli.js"
    require(physical(npm).is_file(),"Не найден npm-cli.js")
    flags=["--ignore-scripts","--no-fund","--no-audit","--registry=https://registry.npmjs.org/",
           "--cache="+str(cache/"npm"),"--no-update-notifier",
           "--userconfig="+str(stage/"empty-user.npmrc"),"--globalconfig="+str(stage/"empty-global.npmrc")]
    communicate([cfg["node"],npm,"ci",*flags,*([]if fetch else ["--offline"])],folder,timeout=720,clean_npm=True)
    for name,h in lock["npm"]["sha256"].items():
        require(file_hash(folder/name)==h,"Установщик изменил опись "+lang)
    deps=read(folder/"package.json")["dependencies"]
    for name,v in deps.items():
        require(read(folder/"node_modules"/name/"package.json")["version"]==v,"Расхождение после установки "+name)
    if lang == layers.COMMON_JS:
        return [lang]
    return [lang+"/"+name for name in ["node_modules","package.json","package-lock.json"]]


def prepare_ps(root,cfg,stage,cache,lock,todo):
    names=[]
    if todo["powershell"]:
        stage.mkdir(parents=True,exist_ok=True)
        for file in ("runtimes.json","packages.mjs"):
            shutil.copyfile(physical(root/file),stage/file)
    for key in todo["powershell"]:
        row=lock["powershell"][key]
        communicate([cfg["node"],stage/"packages.mjs","add","powershell",cache/row["filename"]],stage)
        path="powershell/Modules/"+key
        require(physical(stage/path/row["version"]/(key+".psd1")).is_file(),"Не найден модуль "+key)
        names.append(path)
    return names


def changes(todo):
    return any(todo[k]for k in ("python","powershell","npm","models"))


def summarize(todo):
    return {**todo,"python":{k:len(v)for k,v in todo["python"].items()}}


def postcheck(root,lock,parts):
    remaining=plan(root,lock,parts)
    require(not changes(remaining),"После подключения остались неустановленные компоненты")
    checks={"inventory":True}
    if remaining.get("shared_js"):
        checks["shared_js"] = remaining["shared_js"]
    if "python" in parts or set(parts).intersection(LIGHT):
        py=root/"python/Scripts/python.exe"
        communicate([py,"-I","-B","-m","pip","--isolated","--disable-pip-version-check","check"],root)
        tests=[]
        if "python" in parts:
            tests+=["from decimal import Decimal","import polars as p","assert p.DataFrame({'value':[7,11]}).sum().item()==18"]
        if "tables" in parts:
            tests+=["import duckdb, numpy, pyarrow as pa, pyarrow.parquet as pq, openpyxl",
                    "table=duckdb.sql('select 6*7 as n').to_arrow_table()",
                    "b=pa.BufferOutputStream(); pq.write_table(table,b)",
                    "assert pq.read_table(pa.BufferReader(b.getvalue()),use_threads=False).column('n')[0].as_py()==42"]
        if "readers" in parts:
            tests+=["import io, pymupdf, pypdf, docx, openpyxl, bs4, PIL.Image, lxml.etree",
                    "d=pymupdf.open(); d.new_page(); pdf=d.tobytes(); d.close()",
                    "assert len(pypdf.PdfReader(io.BytesIO(pdf)).pages)==1",
                    "w=docx.Document(); w.add_paragraph('42'); assert w.paragraphs[0].text=='42'",
                    "assert bs4.BeautifulSoup('<b>42</b>','html.parser').b.string=='42'"]
        if set(parts).intersection(LIGHT):
            tests+=["w=openpyxl.Workbook(); w.active['A1']=42; assert w.active['A1'].value==42"]
        if "documents" in parts:
            tests+=["import native_documents as docs, openpyxl","assert docs.__version__=="+repr(lock["version"])]
        if "engineering" in parts:
            tests+=["from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox","assert not BRepPrimAPI_MakeBox(1.,2.,3.).Shape().IsNull()"]
        if "semantic" in parts:
            tests+=["import fastembed"]
        communicate([py,"-I","-B","-c","\n".join(tests)],root)
        checks["python"]=True
    return checks


def publish(root,stage,paths,lock,parts):
    names=selections(parts)
    return layers.activate(root,stage,paths,check=lambda:postcheck(root,lock,names),
        metadata={"version":lock["version"],"inventory":file_hash(LOCK),"components":names})


def install(root,cfg,cache,parts,*,fetch=False):
    lock=read(LOCK)
    todo=plan(root,lock,parts)
    if not changes(todo):
        return {"status":"already-installed","checks":postcheck(root,lock,todo["parts"])}
    physical(cache)
    cache.mkdir(parents=True,exist_ok=True)
    pending=[lock["python"][key]for names in todo["python"].values()for key in names]
    pending+=[lock["powershell"][key]for key in todo["powershell"]]
    if "ocr" in todo["models"]:
        pending.append(lock["models"]["ocr"])
    if "semantic" in todo["models"]:
        pending+=list(lock["models"]["semantic"]["files"].values())
    extra=sum(row["size"]for row in pending if not (cache/row.get("file",row.get("filename"))).exists())
    reserve=todo["payload_bytes"]*3+extra+len(todo["npm"])*230*1024**2
    require(shutil.disk_usage(root).free>reserve,"Проверьте свободное место перед распаковкой набора")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3)as pool:
        list(pool.map(lambda row:download(cache,row,fetch),pending))
    # Use a sibling on the same volume and publish only completed components.
    # Never run npm ci against the user's working directory.
    parent=physical(root/"cache")
    parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="prepare-",dir=parent)as name:
        temp=physical(Path(name))
        stage=temp/"stage"
        copies=prepare_python(root,temp,stage,cache,lock,todo)
        for lang in todo["npm"]:
            copies+=prepare_node(cfg,stage,cache,lock,lang,fetch)
        copies+=prepare_ps(root,cfg,stage,cache,lock,todo)
        return publish(root,stage,copies,lock,todo["parts"])


def main():
    parser=argparse.ArgumentParser(description="Установка проверенных библиотек Native")
    parser.add_argument("action",choices=COMMANDS,nargs="?",default="plan")
    parser.add_argument("--manager",type=Path,required=True,help="Проверенный путь packages.mjs из catalog.manager")
    parser.add_argument("--parts",nargs="+",choices=[*COMPONENTS,*LIGHT,"all"])
    parser.add_argument("--cache",type=Path)
    parser.add_argument("--fetch",action="store_true",help="Загрузить недостающие архивы из зафиксированных источников")
    parser.add_argument("--receipt",help="Номер транзакции для проверки или отката")
    opt=parser.parse_args()
    root,cfg=profile(opt.manager)
    require(opt.action=="install" or not (opt.fetch or opt.cache),"Загрузка и кэш относятся только к установке")
    require(bool(opt.receipt)==(opt.action in ("verify","rollback")),"Для проверки или отката нужен номер квитанции")
    if opt.action=="plan":
        return summarize(plan(root,read(LOCK),opt.parts or ["all"]))
    if opt.action=="install":
        require(opt.parts,"Укажите конкретные компоненты через --parts")
        result=install(root,cfg,opt.cache or root/"cache/analysis",opt.parts,fetch=opt.fetch)
    else:
        require(not opt.parts,"Для проверки и отката достаточно номера квитанции")
        result=layers.verify(root,opt.receipt,rollback=opt.action=="rollback")
    return {name:val for name,val in result.items()if name!="parts"}


if __name__=="__main__":
    try:
        print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError)as err:
        raise SystemExit(str(err))
