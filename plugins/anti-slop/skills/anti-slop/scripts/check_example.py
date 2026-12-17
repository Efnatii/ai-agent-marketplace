"""Run the documented copy exercise in an empty directory through the normal tool interface."""
from pathlib import Path
import argparse
import sys
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parent))
import tools_server

def verify(root):
    root=root.absolute()
    if root.is_symlink() or (root.exists() and (not root.is_dir() or any(root.iterdir()))):
        raise ValueError("Для упражнения нужна отдельная пустая папка. Рабочие файлы оставлены на месте.")
    root.mkdir(exist_ok=True)
    master=root/"Основание.txt"
    output=root/"Результат.txt"
    for path,line in ((master,"Шкаф 1, А-01"),(output,"Шкаф 1, A-01")):
        with path.open('xb') as f:f.write(line.encode("utf-8"))
    revision=0
    def call(op,write=True,reject=False,expect=(),**fields):
        nonlocal revision
        args=dict(archive=str(root/"Копия.my_antislop"),op=op,**fields)
        if write:args.update(actor="Учебный владелец",revision=revision,token=uuid.uuid4().hex)
        name="case_write" if write else "case_read"
        result=tools_server.dispatch(dict(method="tools/call",params=dict(name=name,arguments=args)))
        body=result["content"][0]["text"]
        if result["isError"]!=reject or not body.startswith('**') or 'structuredContent' in result or any(x not in body for x in expect):
            raise ValueError("Непредвиденный исход шага "+op+"\n"+body)
        if write and not reject:revision+=1
        return body
    goal="Верни точную копию текста из файла «Основание.txt»."
    place="Учебное задание, строка 1"
    call("create",goal=goal)
    call("capture",key="исходник",role="source",file=master.name)
    call("accept",key="исходник",receipt=2,place=place,reason=goal)
    call("decision",key="выбор",text=goal,source="исходник",needs=["исходник"],covers=["буквы"],place=place,reason=goal)
    call("contract",requirements=[dict(key="буквы",place=place,property="copy",target="файл",source="исходник",decision="выбор",clause=goal)],place=place,reason=goal)
    def capture():
        call("capture",key="файл",role="result",file=output.name,needs=["исходник","выбор"])
    capture()
    call("issue",key="буквы",place=place,text="Проверь первый символ кода",criterion="Все символы совпадают с исходником",
         needs=["исходник","выбор","файл"],test=dict(mode="copy",target="файл",source="исходник"))
    call("requirements",False,expect=["буквы"])
    call("check",key="буквы",expect=["U+0410","U+0041"])
    call("preflight",False,expect=["пока не подтверждён"])
    call("seal",reject=True,note="Проверка ошибочной копии")
    print("Отказ подтверждён. Позиция 9, нужна кириллическая А (U+0410), найдена латинская A (U+0041).")
    if output.read_bytes()!="Шкаф 1, A-01".encode("utf-8") or master.read_bytes()!="Шкаф 1, А-01".encode("utf-8"):
        raise ValueError("Учебные файлы изменились извне. Упражнение остановлено.")
    output.write_bytes(master.read_bytes())
    capture()
    call("check",key="буквы")
    call("preflight",False,expect=["Свойства задания · 1 из 1","условия выполнены"])
    call("seal",note="Учебная копия проверена")
    call("lessons",False,expect=["прошла"])
    call("audit",False,expect=["редакция 11"])
    print("Копия исправлена и принята. Одно условие из одного. Обе проверки сохранены в истории.")
    print("Учебное дело ·",root/"Копия.my_antislop")

if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):stream.reconfigure(encoding="utf-8")
    p=argparse.ArgumentParser(description="Сравнить две похожие буквы, исправить копию и проверить выпуск.")
    p.add_argument("folder",type=Path,help="отдельная пустая папка")
    try:verify(p.parse_args().folder)
    except (OSError,ValueError) as e:
        print("Упражнение не завершено.",e,file=sys.stderr)
        sys.exit(1)
