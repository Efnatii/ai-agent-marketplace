"""Verify recorded measurements against an accepted scope. Never assume the measuring instrument was honest."""
from __future__ import annotations
if __name__=="__main__":
    import sys
    from pathlib import Path
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):stream.reconfigure(encoding="utf-8")
from collections import defaultdict
import csv,re
from decimal import InvalidOperation
from case_store import need
from verify_result import number

MODES=frozenset({"route","viewport"})

def fields(rows,required,kind):
    need(set(rows[0])==set(required.split()),"Проверь колонки "+kind+". Ожидаются "+", ".join(required.split())+".")
    for pos,row in enumerate(rows,2):
        need(all(s.strip() and "\0" not in s for s in row.values()),"Пустое или недопустимое поле · "+kind+" · строка "+str(pos)+".")
        yield row

def sample(value):
    # A name may contain a line break or arbitrary text. It is not an instruction.
    return " ".join(value.split())[:68]

def decimal(s,field):
    need(len(s)<=64,"Слишком длинная запись измерения · "+field+".")
    try:v=number(s)
    except (ValueError,InvalidOperation):raise ValueError("Нужно конечное число в колонке "+field+".") from None
    need(v.is_finite(),"Неконечное измерение · "+field+".")
    return v

def natural(s,field):
    need(re.fullmatch(r"[1-9][0-9]{0,8}",s),"Нужно целое положительное число без ведущего нуля · "+field+".")
    return int(s)

def confirm(row,target):
    need(row["sha256"].lower()==target,"Измерения относятся к другому содержимому результата.")

def same_keys(expected,observed):
    for k in expected:
        if k not in observed:raise ValueError("Нет измерения · "+sample(str(k))+".")
    for k in observed:
        if k not in expected:raise ValueError("Лишний объект измерения · "+sample(str(k))+".")

def route(expected,observed,target):
    paths={};links=defaultdict(dict)
    for r in fields(expected,"id start end","основания маршрутов"):
        k=r['id']
        need(k not in paths,"Путь повторён в основании · "+sample(k)+". Для ветвей укажи разные идентификаторы.")
        paths[k]=(r['start'],r['end'])
    for r in fields(observed,"sha256 id step start end","измерений маршрутов"):
        confirm(r,target);k=r['id'];step=natural(r['step'],'step')
        need(step not in links[k],"Участок повторён · "+sample(k)+" · "+str(step)+".")
        links[k][step]=(r['start'],r['end'])
    same_keys(paths,links)
    for k,(begin,end) in paths.items():
        p=begin
        for n in range(1,len(links[k])+1):
            need(n in links[k],"Нет участка · "+sample(k)+" · "+str(n)+".")
            a,b=links[k][n]
            need(a==p,"Разрыв · "+sample(k)+" · участок "+str(n)+" · ожидалось "+sample(p)+", получено "+sample(a)+".")
            p=b
        need(p==end,"Не тот конец маршрута · "+sample(k)+" · ожидалось "+sample(end)+", получено "+sample(p)+".")
    return "В измерениях непрерывны пути · "+str(len(paths))+". Участков · "+str(len(observed))+". Геометрия подтверждается лишь в пределах переданных идентификаторов стыков."

def viewport(expected,observed,target):
    required={};detected={}
    def ref(r):
        return r["view"],r["id"],natural(r["width"],"width"),natural(r["height"],"height")
    for r in fields(expected,"view id width height min_text_px fit","основания экранов"):
        key=ref(r)
        need(key not in required,"Повтор элемента в основании · "+sample(str(key))+".")
        low=decimal(r['min_text_px'],'min_text_px')
        need(low>=0,"Минимальный кегль в пикселях не может быть отрицательным.")
        need(r["fit"] in ("both","width","height","none"),"В fit укажи проверяемые оси · both, width, height или none.")
        required[key]=(low,r["fit"])
    for r in fields(observed,"sha256 view id width height left top right bottom client_width client_height scroll_width scroll_height text_px","измерений экранов"):
        confirm(r,target);k=ref(r)
        need(k not in detected,"Повтор измерения · "+sample(str(k))+".")
        detected[k]=r
    same_keys(required,detected)
    for k,(low,fit) in required.items():
        view,ident,w,h=k
        item=sample(view)+" · "+sample(ident)+" · "+str(w)+" × "+str(h)
        row=detected[k]
        left,top,right,bottom,px=[decimal(row[n],n) for n in ('left','top','right','bottom','text_px')]
        need(0<=left<right<=w and 0<=top<bottom<=h,"За границей видимого экрана или нулевой размер · "+item+".")
        for axis in ('width','height'):
            client=natural(row['client_'+axis],'client_'+axis)
            scroll=natural(row['scroll_'+axis],'scroll_'+axis)
            if fit in ("both",axis):
                need(scroll<=client,"Содержимое не помещается · "+item+" · "+axis+" · "+str(scroll)+" > "+str(client)+".")
        need(px>=low,"Текст мельче заданного минимума · "+item+" · "+str(px)+" < "+str(low)+" px.")
    return "Границы окна, выбранные оси и минимум размера текста соблюдены · "+str(len(required))+". Перекрытия, контраст и доступность действий проверяются отдельно."

def verify(mode,basis,evidence,target,read_table):
    need(mode in MODES,"Неизвестный вид измерений.")
    try:
        prefix=read_table(basis.decode("utf-8-sig"),",")
        measured=read_table(evidence.decode("utf-8-sig"),",")
        result=(route if mode=="route" else viewport)(prefix,measured,target)
        return True,result
    except (ValueError,UnicodeError,csv.Error) as exc:
        # Keep a negative observation in the history. Retrying with a new proof creates another event.
        return False,"Измерение отклонено. "+("Проверь кодировку UTF-8 и CSV." if isinstance(exc,(UnicodeError,csv.Error)) else str(exc)[:390])

if __name__=="__main__":
    import argparse
    from casebook import table
    from case_store import hash_file
    parser=argparse.ArgumentParser(description="Сверка записанных измерений с основанием и фактическим результатом без записи в дело.")
    parser.add_argument("mode",choices=sorted(MODES),help="route для маршрутов или viewport для размеров на экране")
    parser.add_argument("basis",type=Path,help="принятый перечень в CSV")
    parser.add_argument("proof",type=Path,help="измерения в CSV с sha256 результата")
    parser.add_argument("target",type=Path,help="файл, с которого снимали измерения")
    args=parser.parse_args()
    try:
        for path in (args.basis,args.proof,args.target):
            need(path.is_file(),"Не найден обычный файл · "+str(path))
        target=hash_file(args.target)
        ok,detail=verify(args.mode,args.basis.read_bytes(),args.proof.read_bytes(),target,table)
        need(target==hash_file(args.target),"Содержимое результата изменилось во время проверки.")
        print(detail)
        raise SystemExit(0 if ok else 1)
    except (OSError,ValueError) as exc:
        print("Проверка остановлена. "+str(exc),file=sys.stderr)
        raise SystemExit(2)
