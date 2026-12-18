"""Decision history, scope-aware checks and recoverable iterations for one task."""
from __future__ import annotations
import sys
from pathlib import Path
if __name__=="__main__":
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(Path(__file__).resolve().parent))
from collections import Counter,defaultdict,deque
import argparse,csv,io,re,os,sqlite3,json
from graphlib import TopologicalSorter,CycleError
import case_store as store
from case_store import need,sha,key,checktext,encode,history,identity,payload,hash_file,relative,local_path
import check_edit,check_answer,verify_result,measurements

FILES=("source","example","result","proof")
READ=("resume","show","impact","history","lessons","examples","audit","preflight","recheck","compare","basis","requirements","plan")
WRITE=("create","capture","accept","decline","withdraw","decision","issue","cancel","reopen","check","repair","learn","retire","pause","continue","seal","promote","contract")
ALL=READ+WRITE+("backup","restore")
# A field that has no meaning for this particular operation must not be silently ignored.
FIELDS={
 "create":("goal","requirements"),
 "contract":("requirements place reason","goal"),
 "requirements":("","key offset limit"),
 "plan":("","key offset limit"),
 "capture":("key role file","owner note needs place covers"),
 "accept":("key receipt reason place","scope exception"),
 "decline":("key receipt reason",""),
 "withdraw":("key reason",""),
 "decision":("key text place reason","owner needs covers source"),
 "issue":("key text place criterion needs test","owner priority expert reason anchors"),
 "cancel":("key reason",""),
 "reopen":("key reason",""),
 "check":("key","note proof passed"),
 "repair":("key issue reason replacements",""),
 "learn":("key issue text scope exception","expert anchors"),
 "promote":("key receipt reason place scope exception","expert anchors"),
 "retire":("key reason",""),
 "pause":("reason",""),"continue":("reason",""),"seal":("note",""),
 "resume":("","offset limit"),"show":("key",""),"impact":("key",""),
 "basis":("","key offset limit query"),
 "history":("","key offset limit"),"lessons":("","query offset limit expert"),
 "examples":("","query offset limit expert"),"preflight":("","offset limit"),"audit":("",""),
 "recheck":("key",""),"compare":("left right",""),
 "backup":("destination",""),"restore":("receipt destination","")
}
TYPES={"equals","copy","contains","absent","count","items","pairs","amount","observed","bytes","bounded","row","set_total","related_rows",*measurements.MODES}
ROLES=dict(source="исходник",example="образец",result="результат",proof="свидетельство",decision="решение",issue="замечание",lesson="опыт")
def require_fields(a,required,extra):
    missing=set(required.split())-a.keys()
    unexpected=a.keys()-set((required+" "+extra).split())
    need(not missing,"Не хватает полей · "+", ".join(sorted(missing))+".")
    need(not unexpected,"Лишние поля для операции · "+", ".join(sorted(unexpected))+".")

def strings(a,*names):
    for k in names:
        if k in a:checktext(a[k],k,4000 if k in ("text","goal","note","reason","criterion","scope") else 384)

def define(a):
    need(type(a) is dict and type(a.get("op")) is str and a["op"] in ALL,"Неизвестное действие с делом.")
    op=a["op"]
    required,extra=FIELDS[op]
    envelope="op archive"+(" actor token revision" if op in WRITE else "")
    require_fields(a,required+" "+envelope,extra)
    strings(a,"actor","owner","goal","note","reason","text","place","criterion","scope","exception","expert","query")
    for k in ("key","issue","proof","token","source"):
        if k in a:key(a[k])
    if op in WRITE:
        need(type(a["revision"]) is int and a["revision"]>=0,"Укажи номер редакции, которую только что прочитал.")
        need(a["actor"]==a["actor"].strip(),"Имя автора должно быть однозначным.")
        if "owner" in a:need(a["owner"].strip()==a["owner"],"Проверь имя владельца.")
        if "role" in a:need(a["role"] in FILES,"Укажи назначение файла.")
        if "priority" in a:need(type(a["priority"]) is int and 1<=a["priority"]<=5,"Приоритет от 1 до 5.")
        if "passed" in a:need(type(a["passed"]) is bool,"Нужен явный исход проверки.")
        if "anchors" in a:
            ids=a["anchors"]
            need(type(ids) is list and 1<=len(ids)<=12 and all(key(k) for k in ids) and len(ids)==len(set(ids)),"Укажи уникальные коды оснований, до 12.")
        if "covers" in a:
            ids=a["covers"]
            need(type(ids) is list and 1<=len(ids)<=128 and all(key(k) for k in ids) and len(set(ids))==len(ids),"Укажи уникальные коды свойств для решения или свидетельства.")
            need(op=="decision" or (op=="capture" and a.get("role")=="proof"),"Привязку к проверкам задают только решения и свидетельства.")
        if "needs" in a:
            keys=a["needs"]
            need(type(keys) is list and len(keys)<=128 and all(key(k) for k in keys) and len(set(keys))==len(keys),"Перечисли зависимости без дубликатов.")
    for name in ("receipt","left","right"):
        if name in a:need(type(a[name]) is int and a[name]>=1,"Поступления нумеруются с 1.")
    if "offset" in a:need(type(a["offset"]) is int and a["offset"]>=0,"Начальная позиция не может быть отрицательной.")
    if "limit" in a:need(type(a["limit"]) is int and 1<=a["limit"]<=50,"Запроси от 1 до 50 записей.")
    return op

class Book:
    def __init__(self,db,p,loading=True):
        self.db=db;self.root=p.parent
        self.case=identity(db)["case"]
        self.id=p.name
        self.log=[];self.nodes={};self.receipts={}
        self.held={};self.verdict={};self.trials=defaultdict(list)
        self.pause=False;self.release=None;self.rev=0;self.last=store.ZERO;self.goal=None
        self.contract={};self.contract_rev=0;self.decisions=set();self._bindings={}
        if loading:
            for e in history(db):self.apply(e)
            need(self.goal is not None,"Дело не имеет начального поручения.")
            self.verify_graph()
    def bindings(self,name):
        """Bind by property or by an explicit dependency. Never normalize the underlying file."""
        node=self.nodes.get(name,{})
        if node.get("role")!="issue" or not self.decisions:return {}
        if name in self._bindings:return self._bindings[name]
        spec=self.contract.get(name,{}).get("spec",{})
        target=spec.get("target",node["test"]["target"])
        statements={node["criterion"],node["text"]}
        if spec.get("clause"):statements.add(spec['clause'])
        if len({v["spec"]["target"] for v in self.contract.values()})==1:statements.add(self.goal)
        answer={}
        def metadata(t):return " ".join(t.split()).strip(" .")
        statements={metadata(t) for t in statements if t}
        scoped=spec.get("decision") or any(name in self.nodes[k].get("covers",()) for k in self.decisions)
        for k in sorted(self.decisions):
            r=self.nodes[k]
            sources=[i for i in r["needs"] if self.nodes.get(i,{}).get("role")=="source"]
            direct=spec.get("decision")==k or name in r.get("covers",())
            part=metadata(r["text"])
            same_clause=any(part==t or (len(t)>16 and (part.startswith(t+". ") or part.endswith(". "+t) or ". "+t+". " in part)) for t in statements)
            dependency=k in node["needs"] or k in self.nodes.get(target,{}).get("needs",{})
            implied=(not scoped and not r.get("covers") and sources and (dependency or same_clause)
                     and bool(spec.get("source") or node["test"].get("source")) and target==node["test"]["target"])
            if direct or implied:answer[k]=r.get("source") or (sources[0] if len(sources)==1 else None)
        self._bindings[name]=answer
        return answer
    def linked(self,name):
        r=self.nodes[name]
        if r["role"]!="issue":return list(r.get("needs",{}))
        return list(dict.fromkeys((*r["needs"],*self.bindings(name))))
    def verify_graph(self):
        edges={}
        for name,r in self.nodes.items():
            edges[name]=set(self.linked(name))
            need(edges[name]<=self.nodes.keys(),"В истории осталось упоминание неизвестного объекта.")
        try:list(TopologicalSorter(edges).static_order())
        except CycleError as ex:raise ValueError("Найдена циклическая зависимость · "+" → ".join(ex.args[1])) from None
    def apply(self,e):
        kind=e["kind"];b=e["body"];n=e["seq"];name=b.get("key")
        self.log.append(e);self.last=e["hash"];self.rev=n
        if kind=="decision":self.decisions.add(name)
        if kind in ("decision","contract","issue","withdraw","accept","reopen","cancel"):self._bindings.clear()
        if kind=="create":
            need(n==1,"Нарушено начало истории.")
            self.goal=b["goal"];self.coordinator=e["actor"]
            if b.get("requirements"):self.bind(b,n)
            return
        need(self.goal is not None and n>1,"В истории нет первого поручения.")
        if kind=="contract":self.bind(b,n);return
        if kind=="pause":self.pause=True;return
        if kind=="continue":self.pause=False;return
        if kind=="seal":
            self.release=dict(seq=n,**b)
            return
        if kind in ("capture","repair"):
            self.receipts[n]=dict(**b,receipt=n)
            if b["role"] in ("source","example"):
                # Content identity is not a decision. Repeated receipts remain in history.
                if b.get("pending"):
                    self.held[n]=self.receipts[n]
                return
            if b.get("same"):return
        if kind=="decline":
            del self.held[b["receipt"]];return
        if kind=="accept":self.held.pop(b["receipt"],None)
        if kind=="check":
            row={**b,"seq":n,"actor":e["actor"]}
            self.trials[name].append(row);self.verdict[name]=row
            return
        if kind=="reopen":
            self.verdict.pop(name,None)
            old=self.nodes[name]
            self.nodes[name]={**old,"active":True,"rev":n,"reason":b["reason"]}
            return
        if kind in ("cancel","withdraw","retire"):
            old=self.nodes[name]
            self.nodes[name]={**old,"active":False,"rev":n,"reason":b["reason"]}
            return
        if kind in ("capture","repair","accept","decision","issue","learn","promote"):
            obj={**b,"rev":n,"active":True}
            if kind=="issue" and b["test"]["target"] not in self.nodes:
                dest=b["test"]["target"]
                self.nodes[dest]=dict(role="result",key=dest,owner=b["owner"],needs={},rev=0,file=None,active=True,planned=True)
            if kind in ("capture","repair"):obj["receipt"]=n
            if kind=="accept":obj={**self.receipts[b["receipt"]],**obj}
            self.nodes[name]=obj
            if kind=="issue":self.verdict.pop(name,None)
            return
        raise ValueError("Неизвестное событие в деле.")
    def node(self,name,roles=(),live=True):
        need(name in self.nodes,"Нет действующего решения для объекта «"+name+"».")
        r=self.nodes[name]
        need(not roles or r["role"] in roles,"Проверь роль объекта «"+name+"».")
        need(not live or r["active"],"Объект «"+name+"» отозван.")
        return r
    def delivery(self,n):
        need(n in self.receipts,"Нет такого поступления.")
        return self.receipts[n]
    def dependencies(self,name,keys):
        need(name not in keys,"Объект не может зависеть от самого себя.")
        return {k:self.node(k)["rev"] for k in keys}
    def closure(self,keys):
        seen=set();pending=deque(keys)
        while pending:
            k=pending.popleft()
            if k in seen:continue
            seen.add(k);r=self.node(k,live=False)
            pending.extend(self.linked(k))
            if r["role"]=="issue" and (proof:=self.verdict.get(k,{}).get("proof")):pending.append(proof)
        return sorted(seen)
    def stamp(self,keys):
        state={}
        for k in self.closure(keys):
            n=self.nodes[k]
            v=self.verdict.get(k)
            state[k]=[n["rev"],v["seq"] if v and n["role"]=="issue" else 0]
        return state
    def impact(self,name):
        self.node(name,live=False)
        down=defaultdict(list)
        for k,x in self.nodes.items():
            for z in self.linked(k):down[z].append(k)
        for k,v in self.verdict.items():
            if v.get('proof'):down[v['proof']].append(k)
        queue=deque([(name,0)]);order=[];seen=set()
        while queue:
            k,level=queue.popleft()
            if k in seen:continue
            seen.add(k);order.append(dict(key=k,level=level,role=self.nodes[k]["role"]))
            queue.extend((child,level+1) for child in sorted(down[k]))
        return order
    def dependency_problems(self,keys):
        errors=[]
        for k in self.closure(keys):
            r=self.nodes[k]
            if not r["active"]:errors.append("Отозвано · "+k)
            if r["role"]=="issue":
                v=self.verdict.get(k)
                if not v or not v["passed"] or not self.current(k,v):errors.append("Сначала проверь · "+k)
            if r.get("planned"):errors.append("Результат ещё не поступил · "+k)
            # An issue stays open on change. Its criterion survives unless explicitly amended.
            if r["role"]!="issue":
                errors.extend("Новая основа · "+k+" ← "+d for d,version in r.get("needs",{}).items() if self.nodes[d]["rev"]!=version)
        return list(dict.fromkeys(errors))
    def current(self,k,v):
        n=self.nodes[k]
        keys=self.linked(k)+([v["proof"]] if v.get("proof") else [])
        return v["issue_rev"]==n["rev"] and v["versions"]==self.stamp(keys) and v.get("requirement_rev",0)==self.contract.get(k,{}).get("rev",0)
    def state(self,k):
        r=self.nodes[k]
        if not r["active"]:return "withdrawn"
        if r.get("planned"):return "planned"
        if r["role"]!="issue":
            return "stale" if self.dependency_problems([k]) else "current"
        v=self.verdict.get(k)
        if not v:return "open"
        if not self.current(k,v) or self.dependency_problems(self.linked(k)):return "stale"
        return "pass" if v["passed"] else "failed"
    def live_state(self,k,changed=None):
        status=self.state(k)
        if status in ("pass","current","failed"):
            if changed is None:
                if self.changes([k]):return "external"
            elif changed and not set(changed).isdisjoint(self.closure([k])):return "external"
        return status
    def file_changed(self,k):
        r=self.nodes[k]
        if not r.get("file") or not r["active"] or r.get("frozen"):return ""
        try:
            p=relative(self.root,r["file"])
            if hash_file(p)!=r["sha"]:return "Содержимое изменилось · "+k
        except (OSError,ValueError):return "Файл недоступен · "+k
        return ""
    def changed_files(self,keys):
        return {k:msg for k in self.closure(keys) if (msg:=self.file_changed(k))}
    def changes(self,keys):
        return list(self.changed_files(keys).values())

    def owner(self,a,role):
        name=a["key"]
        old=self.nodes.get(name)
        prior=[x for x in self.receipts.values() if x["key"]==name]
        first=old or (prior[0] if prior else None)
        if first:
            need(first["role"]==role,"Нельзя изменить роль существующего объекта.")
            need(a.get("owner",first["owner"])==first["owner"],"Владелец объекта уже установлен.")
            return first["owner"]
        return a.get("owner",a["actor"])
    def cap(self,a):
        name=a["key"];role=a["role"]
        owner=self.owner(a,role)
        path=relative(self.root,a["file"])
        need(path.suffix.lower() not in (".pyc",".pyo"),"Выбери исходный документ.")
        h,length=store.hash_chunks(store.file_chunks(path))
        old=self.nodes.get(name)
        deps=self.dependencies(name,a.get("needs",[]))
        if role in ("source","example"):need(not deps,"Связи источника задавай отдельным решением.")
        if role=="proof":need(deps,"Для свидетельства укажи проверенный результат в needs.")
        if role in ("result","proof"):
            need(owner==a["actor"],"Вносить результат или свидетельство вправе его владелец.")
            if old and old.get("needs"):need("needs" in a,"Явно укажи основания новой версии.")
            if old and set(old["needs"])-set(deps):need(a.get("note"),"Укажи причину снятия прежней зависимости.")
            need(not self.dependency_problems(deps) and not self.changes(deps),"Сначала обнови изменившиеся или отозванные основания.")
            for k,r in self.nodes.items():
                if k!=name and r["active"] and r.get("file") and not r.get("frozen") and os.path.normcase(r["file"])==os.path.normcase(a["file"]):
                    need(False,"Один и тот же файл не может быть рабочим результатом и его основанием.")
        new=store.ingest(self.db,lambda:store.file_chunks(path),h,length)
        same=bool(old and old["active"] and old.get("sha")==h and old.get("needs")==deps and old.get("file")==a["file"] and old.get("covers",[])==a.get("covers",[]))
        return dict(key=name,role=role,owner=owner,file=a["file"],sha=h,size=length,needs=deps,
                    place=a.get("place",""),note=a.get("note",""),deduplicated=not new,same=same,
                    pending=role in ("source","example") and not same,**({"covers":a["covers"]} if a.get("covers") else {}))
    def action(self,a):
        op=a["op"];name=a.get("key");actor=a["actor"]
        if op=="create":
            need(not self.log and a["revision"]==0,"Это дело уже начато.")
            return dict(goal=a["goal"],**(dict(requirements=specifications(a["requirements"],a["goal"])) if "requirements" in a else {}))
        if op in ("pause","continue","seal"):need(actor==self.coordinator,"Это действие доступно только владельцу поручения.")
        if op=="continue":
            need(self.pause,"Явная пауза не установлена.")
            return {"reason":a["reason"]}
        need(not self.pause,"Дело поставлено на паузу. Продолжение требует явного решения владельца.")
        if op=="pause":return {"reason":a["reason"]}
        if op=="contract":
            need(actor==self.coordinator,"Состав поручения меняет только его владелец.")
            goals=a.get("goal",self.goal)
            specs=specifications(a["requirements"],goals)
            need(goals!=self.goal or {x["key"]:x for x in specs}!={k:r["spec"] for k,r in self.contract.items()},"Этот состав уже учтён.")
            return dict(goal=goals,requirements=specs,place=a["place"],reason=a["reason"])
        if op=="capture":return self.cap(a)
        if op=="promote":
            need(actor==self.coordinator,"Свойства эталона утверждает владелец поручения.")
            need(name not in self.nodes and not any(s["key"]==name for s in self.receipts.values()),"Присвой принятому образцу отдельное имя.")
            r=self.delivery(a["receipt"])
            need(r["role"]=="result" and r.get("file"),"Нужен зарегистрированный внешний файл результата.")
            release=next((e for e in reversed(self.log) if e["kind"]=="seal" and e["body"]["files"].get(r["key"],{}).get("rev")==r["receipt"]),None)
            need(release,"Выпуск этой версии не подтверждён.")
            need(hash_file_from_db(self.db,r["sha"])==r["sha"],"Вложение повреждено.")
            return {**{q:a[q] for q in ("key","reason","place","scope","exception","receipt")},
                    "role":"example","owner":actor,"needs":{},"sha":r["sha"],"size":r["size"],"file":r["file"],
                    "from_result":r["key"],"from_release":release["seq"],"frozen":True,
                    "expert":a.get("expert",""),"anchors":anchor_ids(a)}
        if op in ("accept","decline"):
            r=self.delivery(a["receipt"])
            need(r["key"]==name and r["role"] in ("source","example") and r["owner"]==actor,
                 "Поступление должно относиться к этому объекту и его владельцу.")
            need(a["receipt"] in self.held,"Поступление уже рассмотрено. Чтобы вернуть его, зарегистрируй новое поступление.")
            if op=="accept":
                if r["role"]=="example":
                    need(a.get("scope") and a.get("exception"),"Укажи, какие свойства образца приняты и что переносить запрещено.")
                else:need("scope" not in a and "exception" not in a,"Условия переноса задаются для образца.")
                path=relative(self.root,r["file"])
                need(hash_file(path)==r["sha"],"Файл изменился после поступления. Сохрани актуальную версию.")
                for k,x in self.nodes.items():
                    if k!=name and x['active'] and x.get('file') and x['role'] in ('result','proof'):
                        need(os.path.normcase(x['file'])!=os.path.normcase(r['file']),"Файл результата нельзя принять как его же основание.")
            return {k:a[k] for k in ("key","receipt","reason","scope","exception","place") if k in a}
        if op in ("cancel","withdraw","retire","reopen"):
            roles={"cancel":("issue",),"withdraw":("source","example","decision","result","proof"),"retire":("lesson",),"reopen":("issue",)}[op]
            old=self.node(name,roles,live=op!="reopen")
            need(actor==old["owner"],"Решение об отзыве или возвращении принимает владелец объекта.")
            if op=="reopen":validate_pair(self,name,old["test"])
            return dict(key=name,reason=a["reason"])
        if op in ("issue","decision"):
            owner=self.owner(a,op)
            need(actor==owner or name not in self.nodes and actor==self.coordinator,"Изменение принадлежит другому владельцу.")
            if op=="decision":need(actor==owner,"Решение регистрирует его владелец.")
            raw=a.get("needs",[])
            if op=="issue":
                need(type(a["test"]) is dict and "target" in a["test"],"Укажи проверяемый объект в test.target.")
                dest=key(a["test"]["target"])
                need(name!=dest,"Задай разные имена замечанию и результату.")
                need(dest in raw,"Включи проверяемый объект в зависимости.")
                needs=self.dependencies(name,[k for k in raw if k!=dest])
                if dest not in self.nodes:
                    need(not any(t["key"]==dest for t in self.receipts.values()),"Объект уже закреплён за поступившим источником.")
                    needs[dest]=0
                else:needs[dest]=self.node(dest,("result",))["rev"]
            else:needs=self.dependencies(name,raw)
            row=dict(key=name,role=op,owner=owner,place=a["place"],text=a["text"],needs=needs)
            if op=="decision":
                row["reason"]=a["reason"]
                if "source" in a:
                    need(a.get("covers") and a['source'] in needs,"Выбранный источник укажи в needs, а свойства решения в covers.")
                    self.node(a["source"],("source",))
                    row['source']=a['source']
                if "covers" in a:
                    choices=[i for i in needs if self.nodes[i]['role']=='source']
                    need(len(choices)<2 or a.get('source'),"При нескольких основаниях явно укажи источник выбранного свойства.")
                    row['covers']=a['covers']
            else:
                test=a["test"];validate_test(self,test,needs);validate_pair(self,name,test)
                row.update(criterion=a["criterion"],priority=a.get("priority",3),test=test,expert=a.get("expert",""),anchors=anchor_ids(a))
                if a.get("reason"):row["reason"]=a["reason"]
                if name in self.nodes:
                    old=self.nodes[name]
                    need(old["active"],"Сначала явно верни отменённое замечание.")
                    if old["test"]!=test or old["criterion"]!=row["criterion"] or set(old["needs"])-set(needs):
                        need(a.get("reason"),"Зафиксируй решение о смене условия или основания, прежде чем менять приёмку.")
                    need(row["anchors"]!=old.get("anchors",[]) or any(row[k]!=old[k] for k in ("place","criterion","test","text","needs","priority","expert")),"То же замечание уже есть. Для повтора с новым основанием используй reopen.")
            return row
        if op=="repair":
            out=self.node(name,("result",))
            need(out["owner"]==actor,"Исправление принадлежит другому владельцу.")
            issue=self.node(a["issue"],("issue",))
            need(issue["test"]["target"]==name and self.live_state(a['issue'])=="failed","Сначала воспроизведи отказ на текущем результате.")
            initial=literal(self.db,out)
            need(a["replacements"] and isinstance(a["replacements"],list) and len(a["replacements"])<=80,"Нужен ограниченный список замен.")
            after=check_edit.expected_bytes(initial,a,"utf-8")
            need(after!=initial,"Результат правки совпадает с исходным текстом.")
            h=sha(after)
            added=store.ingest(self.db,lambda:(after[i:i+store.BLOCK] for i in range(0,len(after),store.BLOCK)),h,len(after))
            return dict(key=name,role="result",owner=actor,file=None,sha=h,size=len(after),needs=dict(out["needs"]),place=out.get("place",""),
                        note=a["reason"],issue=a["issue"],previous=out["receipt"],deduplicated=not added,edits=len(a["replacements"]))
        if op=="check":return self.evaluate(a)
        if op=="learn":
            issue=self.node(a["issue"],("issue",))
            need(name not in self.nodes and not any(t["key"]==name for t in self.receipts.values()),"Задай отдельный код для вывода. Старая запись сохраняется до явного отзыва.")
            v=self.verdict.get(a["issue"])
            need(v and self.live_state(a["issue"]) in ("pass","failed"),"Нужно действующее наблюдение по этому замечанию.")
            return dict(key=name,role="lesson",owner=actor,text=a["text"],scope=a["scope"],exception=a["exception"],
                        expert=a.get("expert",issue.get("expert","")),anchors=anchor_ids(a,issue),issue=a["issue"],check=v["seq"],observed=v["passed"],
                        needs={a["issue"]:issue["rev"]},versions=v["versions"],place=issue["place"])
        if op=="seal":
            review=self.preflight()
            need(review["ready"],"Проверка выпуска не пройдена. "+(" · ".join(review["open"][:4])))
            audit=store.inspection(self.db)
            return dict(note=a["note"],base=audit["last"],files=review["files"],witnesses=review["witnesses"],shared_proofs=review["shared_proofs"],contract=self.contract_rev,
                        tests={k:v["seq"] for k,v in self.verdict.items() if self.nodes[k]["active"]})
        raise ValueError("Действие не поддержано.")
    def evaluate(self,a):
        name=a["key"];r=self.node(name,("issue",))
        test=r["test"]
        deps=self.linked(name)
        observed=test["mode"]=="observed"
        measured=test["mode"] in measurements.MODES
        need(not self.node(test["target"],("result",)).get("planned"),"Результат ещё не поступил. Запиши его через capture.")
        if observed or measured:
            if observed:
                need(a["actor"]==r["owner"],"Результат действия в приложении регистрирует владелец замечания.")
                need("note" in a and "proof" in a and "passed" in a,"Нужны итог действия, привязанное свидетельство и наблюдение.")
            if measured:
                need("proof" in a and "passed" not in a,"Укажи proof с измерениями CSV. Исход определяет программа.")
            p=self.node(a["proof"],("proof",))
            need(not p.get("covers") or name in p["covers"],"Свидетельство явно относится к другому действию.")
            need(test["target"] in p["needs"],"Свидетельство относится к другому результату.")
            need(name not in self.closure([a["proof"]]),"Свидетельство не должно зависеть от собственного вывода.")
            need(p["sha"]!=self.node(test["target"])["sha"],"Выданный файл не служит независимым свидетельством собственного использования.")
            deps.append(a["proof"])
        else:need("passed" not in a and "proof" not in a,"Машинная проверка сама определяет исход.")
        problems=self.dependency_problems(deps)+self.changes(deps)
        need(not problems,"Условия проверки изменились. "+" · ".join(problems[:4]))
        v=self.stamp(deps);target=self.node(test['target'])
        old=self.trials[name][-1] if self.trials[name] else None
        if observed:
            for prior in reversed(self.trials[name]):
                if prior.get("proof_sha")==p["sha"] and prior.get("result_sha")==target["sha"]:
                    need(prior["passed"]==a["passed"],"Противоположный вывод требует нового свидетельства.")
            detail=a["note"];ok=a["passed"]
        elif measured:
            src=self.node(test['source'],('source',))
            ok,detail=measurements.verify(test["mode"],literal(self.db,src),literal(self.db,p),target["sha"],table)
        else:ok,detail=check_contents(self,test)
        need(not self.changes(deps),"Файлы изменились во время проверки. Повтори сверку текущей версии.")
        return dict(key=name,issue_rev=r["rev"],requirement_rev=self.contract.get(name,{}).get("rev",0),versions=v,mode=test["mode"],passed=ok,observation=detail,
                    note=a.get("note","") if not observed else "",result_sha=target["sha"],result=test["target"],
                    proof=a.get("proof"),proof_sha=p["sha"] if observed or measured else None,attempt=len(self.trials[name])+1,
                    repeated=bool(old and old["versions"]==v and old["issue_rev"]==r["rev"] and not old["passed"] and not ok))
    def bind(self,body,n):
        # A separate, versioned list of duties survives cancellation or replacement of a test.
        before=self.contract
        self.contract={};self.contract_rev=n
        for item in body["requirements"]:
            name=item["key"]
            same=before.get(name,{}).get("spec")==item and self.goal==body["goal"]
            self.contract[name]=dict(spec=item,rev=before[name]["rev"] if same else n)
        self.goal=body["goal"]
    def coverage(self,details=False):
        gaps=[];rows=[]
        if not self.contract:gaps.append("Нет перечня свойств из задания. Укажи требования через contract и сверь их с источником.")
        expected=defaultdict(set);scopes=defaultdict(list)
        for name,entry in self.contract.items():
            spec=entry["spec"];target=spec["target"]
            expected[target].add(spec["property"])
            scopes[target].append(spec)
            issue=self.nodes.get(name)
            v=self.verdict.get(name)
            if not issue or issue["role"]!="issue" or not issue["active"]:gap="Нет действующего замечания"
            elif not property_matches(spec,issue["test"]):gap="Условие не покрывает свойство "+spec["property"]+" для "+target
            elif not v or v["seq"]<=entry["rev"]:gap="Проверь после фиксации требования"
            elif self.state(name)!="pass":gap="Нет успешной проверки текущего результата"
            else:gap=""
            if gap:gaps.append(gap+" · "+name+" · "+spec["place"])
            before=len(gaps)
            approvals=self.bindings(name)
            unbound=[k for k in approvals if not self.nodes[k].get("covers") and k!=spec.get("decision")]
            if len(unbound)>1 and len({approvals[k] for k in unbound})>1:
                gaps.append("У свойства "+name+" разные основания. Укажи решение владельца в decision или свяжи его через covers.")
            if spec.get("decision") and spec["decision"] not in approvals:
                gaps.append("Не найдено привязанное решение · "+spec["decision"]+" · "+name)
            for k,chosen in approvals.items():
                decision=self.nodes[k]
                if not decision["active"]:gaps.append("Отозвано решение по свойству · "+k+" · "+name)
                elif decision.get("covers") and name not in decision["covers"]:gaps.append("Решение относится к другому свойству · "+k+" · "+name)
                elif spec.get("source") and spec.get("source")!=chosen:
                    gaps.append("Расхождение с решением "+k+" для "+name+". Требуется "+(chosen or "уточнить источник")+", в перечне "+spec["source"]+".")
            if not gap and len(gaps)>before:gap=gaps[before]
            rows.append(dict(**entry,gap=gap,check=v and v["seq"],bindings=approvals))
        for name,node in self.nodes.items():
            if not node["active"]:continue
            if node["role"]=="result" and name not in expected:gaps.append("В задании не указаны свойства выдачи · "+name)
            if node["role"]=="issue":
                gaps.extend(duty_gaps(node["text"]+" "+node["criterion"],expected.get(node["test"]["target"],set()),name))
        # Never let an independent good file discharge a requirement on a bad file.
        # Mixed deliverables need their own literal clause. A global quantifier wins.
        every=re.search(r"\b(?:об[ае]\b|кажд\w* (?:из |файл|результат|экземпляр|документ|текст)|все (?:файл|результат|экземпляр|документ|текст)|(?:every|each|both|all) (?:files?|results?|outputs?|copies))",self.goal,re.I)
        sources={k:s for k,s in self.nodes.items() if s['active'] and s['role']=='source'}
        for target,props in expected.items():
            spec=scopes[target];node=self.nodes.get(target,{})
            subject=" ".join(x["clause"] for x in spec if x.get("clause"))
            mixed=len(expected)>1 and not every and subject and independent_task(subject)
            instruction=subject if mixed else self.goal
            gaps.extend(duty_gaps(instruction,props,target))
            gaps.extend(binding_gaps(instruction,spec,target))
            for x in spec:
                if x.get("clause"):gaps.extend(duty_gaps(x["clause"],props,target))
            if not props<=PARTIAL or not sources or not node.get("sha"):continue
            parents=self.closure([target])
            linked=[s for k,s in sources.items() if k in parents] or list(sources.values())
            # A local observation cannot justify an unrelated change to the original.
            differing=[s for s in linked if s["sha"]!=node["sha"]]
            if not differing:continue
            if all(x.get("outside") and permitted_excerpt(x.get("clause","")) for x in spec):continue
            reason="Проверена только часть. Остальные байты отличаются от принятого основания"
            sample=differing[0]
            if details and max(node["size"],sample["size"])<=store.BLOCK:
                try:
                    old=literal(self.db,sample).decode("utf-8-sig");new=literal(self.db,node).decode("utf-8-sig")
                    if old!=new:
                        difference=check_answer.difference(old,new)
                        reason+=". Позиция "+str(difference["position"])+" · "+difference['expected'].get('code','конец текста')+" → "+difference['observed'].get('code','конец текста')
                except UnicodeError:pass
            gaps.append(reason+" · "+target+" ← "+sample["key"]+". Сверь весь результат либо укажи в contract место разрешения на отдельный результат и границы остальных изменений.")
        return rows,list(dict.fromkeys(gaps))
    def preflight(self):
        open_items=[];files={};witnesses=[];measured=[];covered=set()
        if self.pause:open_items.append("Задана пауза.")
        for n,r in self.held.items():open_items.append("Не рассмотрено поступление № "+str(n)+" · "+r['key'])
        active=[k for k,r in self.nodes.items() if r["active"] and r["role"] not in ("lesson",)]
        issues=[k for k in active if self.nodes[k]["role"]=="issue"]
        if not issues:open_items.append("Нет действующих критериев приёмки.")
        duties,gaps=self.coverage(True)
        open_items.extend(gaps)
        for k in active:
            n=self.nodes[k];role=n["role"];s=self.state(k)
            if role=="issue":
                if s!="pass":open_items.append(STATUS[s]+" · "+k+" · "+n["place"])
                else:
                    covered.add(n["test"]["target"])
                    if n["test"]["mode"]=="observed":witnesses.append(k)
                    if n["test"]["mode"] in measurements.MODES:measured.append(k)
            elif role=="result":
                if not n.get("file"):open_items.append("Вариант хранится только в деле · "+k)
                else:files[k]=dict(file=n["file"],sha=n["sha"],rev=n["rev"])
                if s=="stale":open_items.extend(self.dependency_problems([k]))
            elif role=="decision" and s=="stale":open_items.append("Прежнее основание решения · "+k)
        if not files:open_items.append("Нет внешнего результата для приёмки.")
        for k in files:
            if k not in covered:open_items.append("Нет действующей успешной проверки · "+k)
        # Inspect all active inputs/results. An obsolete piece of evidence which is not
        # used by any current test must not veto an unrelated release.
        visible=[k for k in active if self.nodes[k]["role"]!="proof"]
        visible.extend(v["proof"] for k,v in self.verdict.items() if k in issues and v.get("proof"))
        changed=self.changed_files(visible)
        open_items+=list(changed.values())
        progress=self.progress(duties,changed)
        proofs=defaultdict(list)
        for k in witnesses:proofs[self.verdict[k]["proof_sha"]].append(k)
        shared=[v for v in proofs.values() if len(v)>1]
        for group in shared:
            if any(not set(group)<=set(self.nodes[self.verdict[k]["proof"]].get("covers",())) for k in group):
                open_items.append("Одно свидетельство для разных действий · "+", ".join(group)+". Проверь каждое действие, укажи его место и общий перечень covers либо представь отдельные наблюдения.")
                continue
            notes=[self.verdict[k]['observation'].strip() for k in group]
            if len(set(notes))<len(notes):
                open_items.append("Один и тот же вывод для нескольких действий · "+", ".join(group)+". Запиши отдельное наблюдение по каждому действию.")
        return dict(ready=not open_items,open=list(dict.fromkeys(open_items)),files=files,witnesses=witnesses,measurements=measured,shared_proofs=shared,proof_files=len(proofs),
                    requirements=len(duties),matched=progress["confirmed"],contract=self.contract_rev,progress=progress,
                    total=len(issues),scope="Сверены заявленные требования и внешние файлы. Сверь перечень с полным поручением. Наблюдение заявляет проверяющий.")
    def recorded(self):
        """Ledger counts only, without rescanning large files during a write transaction."""
        assigned=[k for k in self.contract if k in self.nodes and self.nodes[k]["role"]=="issue" and self.nodes[k]["active"]]
        seen=[k for k in assigned if k in self.verdict and self.current(k,self.verdict[k])]
        return dict(total=len(self.contract),assigned=len(assigned),checked=len(seen),
                    failed=sum(not self.verdict[k]["passed"] for k in seen),
                    observed=sum(r["spec"]["property"]=="observed" for r in self.contract.values()),
                    files=sum(r["active"] and r["role"]=="result" and bool(r.get("file")) for r in self.nodes.values()))
    def progress(self,rows,changes=(),full=False):
        """One count per required property. Reading this never accepts a delivery."""
        missing=[];actions=[];confirmed=manual=expected_manual=0
        for e in rows:
            spec=e["spec"];k=spec["key"];item=self.nodes.get(k)
            expected_manual+=int(spec["property"]=="observed")
            if not item or item["role"]!="issue" or not item["active"]:
                status="unassigned"
            else:
                status=self.live_state(k,changes) if changes else self.state(k)
                if status=="pass" and e["gap"]:status="incomplete"
            if status=="pass":
                confirmed+=1
                manual+=int(item["test"]["mode"]=="observed")
                continue
            action=(spec.get("action") or (item.get("criterion") if item and item["role"]=="issue" else None)
                    or spec.get("clause") or spec["property"])
            row=dict(key=k,place=spec["place"],property=spec["property"],target=spec["target"],status=status,action=action)
            if status=="unassigned":missing.append(row)
            else:actions.append(row)
        rank={"failed":0,"external":1,"stale":2,"incomplete":3,"unassigned":4,"open":5,"planned":6}
        left=sorted(missing+actions,key=lambda m:(rank.get(m["status"],7),self.nodes.get(m["key"],{}).get("priority",2)))
        return dict(total=len(rows),confirmed=confirmed,manual=manual,expected_manual=expected_manual,
                    unassigned=len(missing),unresolved=len(left),first_missing=missing[:3],outstanding=left if full else left[:3])
    def resume(self,a):
        issues=[];totals=Counter();visible=[k for k,r in self.nodes.items() if r["active"] and r["role"] not in ("lesson","proof")]
        stale_proof=[x["proof"] for x in self.verdict.values() if x.get("proof")]
        changed=self.changed_files(visible+stale_proof)
        changes=list(changed.values())
        for name,n in self.nodes.items():
            if not n["active"] or n["role"]!="issue":continue
            status=self.live_state(name,changed)
            totals[status]+=1
            if status=="pass":continue
            v=self.verdict.get(name)
            issues.append(dict(key=name,priority=n['priority'],place=n['place'],requirement=n['text'],criterion=n['criterion'],
                               status=status,expert=n["expert"],target=n["test"]["target"],attempts=len(self.trials[name]),
                               observation=(v or {}).get("observation",""),repeat=bool(v and v.get("repeated")),rev=n["rev"]))
        issues.sort(key=lambda i:(i["priority"],i["rev"]))
        selected=[dict(key=k,rev=r["rev"],role=r["role"],place=r.get("place",""),value=r.get("file") or r.get("text",""),status=self.live_state(k,changed),scope=r.get("scope",""))
                  for k,r in self.nodes.items() if r["active"] and r["role"] in ("decision","example","source")]
        next_step="Проверь рабочую выдачу по всем условиям через preflight."
        if self.release and self.release["seq"]==self.rev and not changes:next_step="Выпуск проверен по заявленным условиям. Сверь состав и адресатов перед передачей."
        if not issues and any(r.get("role")=="result" and r["active"] and not r.get("file") for r in self.nodes.values()):next_step="Восстанови проверенный вариант в новый внешний файл, зарегистрируй его и повтори приёмку."
        if issues:
            i=issues[0];next_step="Открой "+i["key"]+" · "+i["place"]+". "
            next_step+=("Измени основание проверки или способ исправления. Повтор уже воспроизведён." if i["repeat"] else
                       "Проверь исправление в текущей версии." if i["status"]=="stale" else
                       "Воспроизведи замечание и исправь результат." if i["status"]=="failed" else "Выполни проверку по критерию.")
        duties,gaps=self.coverage()
        progress=self.progress(duties,changed,full=bool(a.get("_all_properties")))
        if gaps and not issues:next_step=gaps[0]+". Открой requirements."
        if changes:next_step="Сверь изменившийся файл с принятым поступлением до повторной записи."
        if self.held:next_step="Уточни статус поступления № "+str(min(self.held))+" по решению владельца. Продолжай независимые проверки."
        if self.pause:next_step="Явная пауза. Дождись команды владельца о продолжении."
        focus=self.closure([i["key"] for i in issues[a.get('offset',0):a.get('offset',0)+1]])
        selected.sort(key=lambda r:(r["key"] not in focus,-r['rev']))
        return dict(goal=self.goal,paused=self.pause,changes=changes,next_step=next_step,pending=[dict(receipt=k,key=r["key"],file=r["file"]) for k,r in self.held.items()],
                    latest_release=self.release and self.release["seq"],counts=dict(totals),decisions=selected[:6],decision_count=len(selected),
                    contract=self.contract_rev,requirements=len(self.contract),gaps=len(gaps),progress=progress,
                    **page(issues,a,6))
    def query(self,a):
        op=a['op']
        if op=="audit":return store.inspection(self.db)
        if op=="plan":return method_plan(self,a)
        if op=="requirements":
            rows,gaps=self.coverage(True)
            changed=self.changed_files(k for k,r in self.nodes.items() if r["active"] and r["role"]=="issue")
            for entry in rows:
                name=entry["spec"]["key"]
                if not entry["gap"] and self.live_state(name,changed)=="external":
                    entry["gap"]="Изменился внешний файл"
                    gaps.append(entry["gap"]+" · "+name)
            if a.get("key"):rows=[x for x in rows if x["spec"]["key"]==a["key"]]
            return dict(contract=self.contract_rev,gaps=gaps,**page(rows,a,8))
        if op=="preflight":
            # Always check the full set. Pagination changes only the rendered explanation.
            z=self.preflight()
            if "limit" in a or "offset" in a:z["detail"]=page(z["open"],a,8)
            return z
        if op=="resume":return self.resume(a)
        if op=="impact":return dict(affected=self.impact(a['key']))
        if op=="basis":
            scope=self.closure([a["key"]]) if a.get("key") else self.nodes
            records=[];want=a.get("query","").casefold()
            for k in scope:
                n=self.nodes[k]
                if n["role"] not in ("decision","example","source") or not n["active"]:continue
                if want and want not in encode(n).casefold():continue
                records.append({**n,"status":self.live_state(k)})
            return page(sorted(records,key=lambda x:-x['rev']),a,6)
        if op=="compare":
            l,r=[self.delivery(a[k]) for k in ("left","right")]
            return dict(left=l,right=r,equal=l["sha"]==r["sha"],same_purpose=l["key"]==r["key"] and l["role"]==r["role"])
        if op=="history":
            entries=[e for e in self.log if not a.get("key") or a["key"] in (e["body"].get("key"),e["body"].get("issue"),e["body"].get("result"))]
            return page(entries,a,15)
        if op=="recheck":
            n=self.node(a['key'],("issue",))
            need(n['test']['mode']!="observed","Это проверка в приложении. Повтори действие и предъяви актуальное свидетельство.")
            if n["test"]["mode"] in measurements.MODES:
                proof=self.verdict.get(a['key'],{}).get("proof")
                need(proof,"Сначала выполни check с измерениями для этой проверки.")
                a={**a,"proof":proof}
            return self.evaluate(a)
        if op=="show":
            k=a["key"];n=self.node(k,live=False);v=self.verdict.get(k)
            deps=self.linked(k)+([v["proof"]] if v and v.get("proof") else [])
            return dict(node=n,dependencies=[dict(key=q,rev=self.nodes[q]['rev'],status=self.live_state(q)) for q in self.closure(deps)],
                        status=self.live_state(k),changes=self.changes([k]+deps),last_check=v,attempts=len(self.trials.get(k,[])),
                        pending=[n for n,b in self.held.items() if b["key"]==k])
        if op in ("examples","lessons"):
            records=[]
            want=a.get('query','').casefold()
            for k,n in self.nodes.items():
                if not n["active"]:continue
                record=None
                if op=="examples" and n["role"]=="example":
                    record={**n,"available":not bool(self.file_changed(k))}
                if op=="lessons" and n["role"]=="lesson":
                    src=self.nodes[n['issue']]
                    record={**n,"current":bool(src['active'] and self.verdict.get(n['issue'],{}).get('seq')==n['check']
                                    and self.current(n['issue'],self.verdict[n['issue']]) and not self.changes(n['versions']))}
                if record and want in encode(record).casefold() and (not a.get("expert") or record.get("expert")==a["expert"]):records.append(record)
            if op=="lessons":
                records.extend(r for r in self.observations() if want in encode(r).casefold() and (not a.get("expert") or r["expert"]==a["expert"]))
            records.sort(key=lambda x:-x["rev"])
            return page(records,a,6)
        if op=="restore":
            item=self.delivery(a["receipt"])
            out=relative(self.root,a["destination"],new=True)
            need(out.suffix.casefold() in (".txt",".md",".csv",".tsv",".pdf",".xlsx",".docx",".frw",".cdw",".png",".jpg",".json",".zip",".dxf",".svg",".html",".pptx",".ods",".odt",".rtf",".xml"),
                 "Для восстановления выбери поддерживаемый формат данных.")
            original=item.get("file")
            while not original and item.get("previous"):
                need(item["previous"]<item["receipt"],"Нарушена цепочка версий.")
                prior=self.delivery(item["previous"])
                original=prior.get("file")
                if not original:item=prior
            item=self.delivery(a["receipt"])
            if original:need(Path(original).suffix.lower()==out.suffix.lower(),"Восстанови расширение оригинала.")
            need(hash_file_from_db(self.db,item["sha"])==item["sha"],"Перед восстановлением не прошла проверка.")
            return store.restore(self.db,item["sha"],out)
        raise ValueError("Неизвестный вопрос к делу.")
    def observations(self):
        """One lesson per comparable episode. Every attempt stays in the append-only history."""
        def basis(v):
            # Include recorded versions of inputs, decisions, environment and other
            # dependent checks. Ignore only the file under test and the observation.
            deps={k:x for k,x in v["versions"].items() if k not in (v.get("result"),v.get("proof"))}
            return sha(encode([v["issue_rev"],v.get("requirement_rev",0),v["mode"],v["result"],deps]))
        def entry(name,failures,fixed,changed):
            first=failures[0];last=failures[-1];rev=first["issue_rev"]
            n=self.log[rev-1]["body"]
            if self.log[rev-1]["kind"]=="reopen":
                n=next(e["body"] for e in reversed(self.log[:rev-1]) if e["kind"]=="issue" and e["body"]["key"]==name)
            latest=self.verdict.get(name,{})
            reobserved=fixed if fixed and fixed["result_sha"]==last["result_sha"] else None
            if reobserved:fixed=None
            end=fixed or reobserved or last
            scope_key=end["versions"].get(end["result"],[0])[0]
            change=self.receipts.get(scope_key,{})
            return dict(key=name,role="trial",owner=first["actor"],issue=name,rev=end["seq"],check=first["seq"],text=n["text"],
                        scope=n["place"]+" · "+n["criterion"],exception="Только для указанной проверки. Сверь новое основание и ограничения.",
                        expert=n.get("expert",""),anchors=n.get("anchors",[]),observed=False,attempt=first["attempt"],failure=first["observation"],
                        attempts=len(failures),last_failure=last["seq"],last_observation=last["observation"],
                        basis=basis(first),changed_basis=changed,check_ids=[x["seq"] for x in failures],
                        reobserved_at=reobserved["seq"] if reobserved else None,
                        before=first["result_sha"],after=fixed["result_sha"] if fixed else None,passed_at=fixed["seq"] if fixed else None,
                        change=change.get("note","") if fixed else "",success=fixed["observation"] if fixed else "",
                        current=bool(latest.get("seq")==end["seq"] and self.live_state(name) in ("pass","failed")))
        for name,trials in self.trials.items():
            failures=[];fixed=None
            for v in trials:
                if failures:
                    changed=basis(failures[0])!=basis(v)
                    if changed or (fixed and not v["passed"]):
                        yield entry(name,failures,fixed,changed and not fixed)
                        failures=[];fixed=None
                if not v["passed"]:failures.append(v)
                elif failures:fixed=v
            if failures:yield entry(name,failures,fixed,False)

def page(items,a,default):
    pos,n=a.get("offset",0),a.get("limit",default)
    return dict(records=items[pos:pos+n],total=len(items),offset=pos,next_offset=pos+n if pos+n<len(items) else None)

def hash_file_from_db(db,h):return store.hash_chunks(payload(db,h))[0]

def literal(db,r):
    need(r["size"]<=8*store.BLOCK,"Для больших данных используй сверку байтов или зарегистрируй внешнее наблюдение.")
    return b"".join(payload(db,r["sha"]))

STATUS=dict(open="Открыто",failed="Не выполнено",stale="Нужна перепроверка",external="Файл изменился",withdrawn="Отозвано",current="Действует")
STATUS["pass"]="Условие выполнено"
STATUS["planned"]="Ожидается результат"
SPEC={
 "equals":("value",""),"contains":("value",""),"absent":("value",""),"count":("value number",""),
 "items":("source","field other_field delimiter other_delimiter"),
 "related_rows":("source fields unique","other_fields numeric key_size allow_blank delimiter other_delimiter"),
 "pairs":("source directed",""),
 "amount":("value line unit",""),
 "row":("field id column value","delimiter"),
 "set_total":("field quantity price value","delimiter"),
 "bytes":("source",""),"copy":("source",""),"bounded":("source replacements",""),
 "observed":("action",""),
 "route":("source",""),"viewport":("source","")
}
PARTIAL={"contains","absent","count","row","amount"}
ANNOTATIONS={"key","property","place","clause","outside","decision"}
def specifications(items,goal):
    need(type(items) is list and 1<=len(items)<=512,"Укажи от 1 до 512 свойств, каждое с местом поручения.")
    seen=set()
    for spec in items:
        need(type(spec) is dict and type(spec.get("property")) is str and spec["property"] in SPEC,"Укажи свойство из задания.")
        mode=spec["property"]
        req,opt=SPEC[mode]
        require_fields(spec,"key place property target "+req,opt+" clause outside decision")
        if "decision" in spec:key(spec["decision"])
        strings(spec,"place","outside")
        if "clause" in spec:
            checktext(spec["clause"],"фраза из поручения",1600)
            need(spec["clause"] in goal,"Укажи неизменённый фрагмент действующего поручения в clause.")
        if "outside" in spec:need(mode in PARTIAL and spec.get("clause"),"Основание для частичной проверки должно содержать фразу из поручения.")
        name=key(spec["key"]);target=key(spec["target"])
        need(name!=target and name not in seen,"У каждого свойства нужен отдельный код замечания.")
        seen.add(name)
        if "source" in spec:need(key(spec["source"]) not in (name,target),"В требовании укажи отдельный исходник.")
        if "replacements" in spec:
            a=spec["replacements"]
            need(type(a) is list and 1<=len(a)<=80,"Задай допустимые замены до приёмки.")
            for edit in a:
                need(type(edit) is dict,"Проверь описание замены.")
                require_fields(edit,"old new","line occurrence")
                checktext(edit["old"],"фрагмент",32000)
                need(type(edit["new"]) is str and len(edit["new"])<=32000,"Проверь замену.")
                for k in ("line","occurrence"):
                    if k in edit:need(type(edit[k]) is int and edit[k]>0,"Проверь позицию замены.")
        validate_test(None,dict(mode=mode,**{k:v for k,v in spec.items() if k not in ANNOTATIONS}),{target,spec.get("source")})
    need(not seen.intersection({k for x in items for k in (x["target"],x.get("source"))}),"Совпали коды требования и файла.")
    need(len(encode(items).encode("utf-8"))<=2*1024*1024,"Перечень требований слишком велик. Ссылайся на принятые источники.")
    return items

def property_matches(spec,test):
    if spec["property"]!=test["mode"] and (spec["property"],test["mode"])!=("copy","bytes"):return False
    # Compare independently fixed targets, sources, exact values, units, permitted changes and actions.
    return encode({k:v for k,v in spec.items() if k not in ANNOTATIONS})==encode({k:v for k,v in test.items() if k!="mode"})

def independent_task(text):
    return bool(re.search(r"\b(?:резюме|конспект|кратк\w* (?:описан|обзор|выжимк)|карточк|пересказ|отдельн\w* (?:список|сводк|заголов|пояснен|отчет|таблиц)|summary|abstract|separate (?:note|caption|description|report|title)|independent\w* (?:written )?title)",text,re.I))

def discussion(text):
    return bool(re.search(r"^(?:(?:поясни|объясни|опиши|расскажи|рассмотрим|уточни|дай (?:пояснени\w*|определени\w*|объяснени\w*))\b|(?:как|почему|зачем|что (?:такое|значит)|чем)\b.{0,220}\?|(?:what (?:is|does)|explain|how (?:to|can|do))\b)",text.strip(),re.I))

def permitted_excerpt(text):
    s=text.casefold().replace("ё","е")
    return bool(independent_task(s) or discussion(s) or re.search(
        r"\b(?:отдельн\w*|свободн\w* (?:пересказ|описан|форм)|(?:разреш|допуст)\w* (?:правк|измени|перефраз)|(?:можно|разрешено) (?:менять|изменять|переписать)|остальн\w* (?:на твое|можно|произвольн)|достаточно (?:наличия|проверить|упомянуть)|только (?:пометк|упоминан|наличи|провер\w* (?:фраз|слово|наличи))|(?:вынеси|укажи|включи|вставь) в (?:заголов|нов\w+|отдельн\w+)|include.{0,96}(?:title|header|subject)|mention only|free paraphrase)",s))

def duty_gaps(text,props,name):
    """High precision reminders supplement the explicit list. They cannot infer its completeness."""
    raw=" ".join(text.casefold().replace("ё","е").split())
    clauses=re.split(r"(?<=[.!?])\s+|[;\n]+",raw)
    clean=[]
    for clause in clauses:
        if discussion(clause) and not re.search(r"\b(?:затем|после этого|и (?:скопируй|измени|замени)|then copy)\b",clause):continue
        if re.search(r"\b(?:вопрос|услови\w*|требован\w*|задач\w*)\b.{0,80}(?:сня[тл]|отмен|уже не актуал)|\b(?:забудь|отмени|отказываюсь от|больше не нуж)\b",clause):continue
        clean.append(re.sub(r'«[^»]+»|“[^”]+”|"[^"]+"'," ",clause))
    s=" ".join(clean)
    checks=(
       (r"\b(?:побайтн\w*|байт в байт|byte[- ]for[- ]byte|bitwise identical)\b",{"bytes"},"Для побайтовой копии нужна сверка bytes с принятым исходником"),
       (r"\b(?:точн\w* (?:копи\w*|скопир\w*)|(?:скопир\w*|перенес\w*|воспроизве\w*) (?:точно|дословно|без изменени\w*|один в один)|буква в букву|символ в символ|exact copy|copy verbatim|verbatim copy)\b",{"copy","bytes"},"Для точной копии нужны copy или bytes с принятым исходником"),
       (r"\b(?:замен\w* только|(?:измени|исправь) только|только (?:следующие )?(?:правки|замены)|кроме (?:указанных|перечисленных) (?:правок|замен)|остально\w* (?:не меня\w*|остав\w* без изменени\w*)|replace only|change only|leave the rest unchanged)\b",{"bounded"},"Для ограниченной правки нужны bounded, исходник и допустимые замены"),
       (r"\b(?:провер\w* (?:вручную )?в (?:целевом|родном|нативном|самом) приложении|откро\w* (?:выданн\w* )?файл в приложении|test in the native application)\b",{"observed"},"Для действия в приложении нужна отдельная проверка observed со свидетельством"))
    checks+=(
       (r"\b(?:скопируй|воспроизведи|передай|верни|повтор\w*|отдай|перепечатай|сохрани)\b.{0,80}\b(?:без (?:малейш\w* )?(?:изменени\w*|правок|редактирован\w*)|как есть|посимвольно|в точности|ровно с оригинала|целиком)|\b(?:полно\w* совпадени\w* (?:исходник|оригинал)|копи\w* 1 в 1|copy .{0,70}exactly|(?:source|original) (?:text|file) unchanged|дубликат.{0,40}с точностью)",{"copy","bytes"},"Для точной копии нужны copy или bytes с принятым исходником"),
       (r"\b(?:единственн\w+ замен\w*|только в строке|остальн\w+ оставь|сохрани остальн\w+)\b",{"bounded"},"Для ограниченной правки нужны bounded, исходник и допустимые замены"))
    out=[]
    for pat,allowed,why in checks:
        if allowed.intersection(props):continue
        for match in re.finditer(pat,s):
            if re.search(r"\b(?:не|не требуется|не нужна|без|no|do not|not an?)\s*$",s[:match.start()]):continue
            if re.match(r"\s+(?:не нужна|не требуется|не нужен)\b",s[match.end():]):continue
            out.append(why+" · "+name);break
    return out

def validate_test(book,t,needs):
    need(type(t) is dict and type(t.get("mode")) is str and t.get("mode") in SPEC,"Выбери способ проверки по свойству результата.")
    mode=t["mode"]
    req,opt=SPEC[mode]
    require_fields(t,"mode target "+req,opt)
    name=key(t["target"])
    need(name in needs,"Укажи результат среди зависимостей замечания.")
    if "source" in t:
        ref=key(t["source"])
        need(ref!=name and ref in needs,"Основание нужно указать отдельно от результата и добавить к зависимостям.")
        if book is not None:book.node(ref,("source",))
    if "value" in t:checktext(t["value"],"ожидаемое значение",64000)
    strings(t,"action","unit","field","other_field","column","quantity","price","id")
    if "field" in t and "other_field" not in t and mode=="items":need(False,"Явно укажи ключи обеих таблиц.")
    if "other_field" in t:need("field" in t,"Не задан ключ первой таблицы.")
    if mode=="related_rows":
        need(type(t["unique"]) is bool and type(t.get("allow_blank",False)) is bool,"Задай режим кратности и пустых полей.")
        for name in ("fields","other_fields","numeric"):
            if name not in t:continue
            cols=t[name]
            need(type(cols) is list and (0 if name=="numeric" else 2)<=len(cols)<=64,"Укажи от двух до 64 связанных колонок.")
            for label in cols:checktext(label,"колонка",240)
            need(len(cols)==len(set(cols)),"Колонки в одной группе должны быть различны.")
        fields=t['fields'];size=t.get('key_size',1)
        need(len(fields)==len(t.get("other_fields",fields)),"Сопоставь каждую исходную колонку с одной выходной.")
        need(type(size) is int and 1<=size<len(fields),"Ключ должен определять хотя бы одно зависимое поле.")
        need(set(t.get("numeric",[]))<=set(fields[size:]),"Числовые поля указываются именами исходника. Ключи сравниваются как текст.")
    for k in ("delimiter","other_delimiter"):
        if k in t:need(t[k] in ("\t",",",";"),"Нужен разделитель CSV или TSV.")
    if mode=="amount":
        need(type(t["line"]) is int and t["line"]>=1 and len(t["unit"])<=36,"Проверь строку и единицу.")
        check_answer.rational(t["value"])
    if mode=="set_total":
        need(len({t["field"],t["quantity"],t["price"]})==3,"Колонки ключа, количества и цены должны различаться.")
        verify_result.number(t["value"])
    if mode=="count":need(type(t["number"]) is int and 0<=t["number"]<=10000000,"Задай неотрицательное число вхождений.")
    if mode=="pairs":need(type(t["directed"]) is bool,"Укажи, важно ли направление.")
    if mode=="bounded":
        need(type(t["replacements"]) is list and 1<=len(t["replacements"])<=80,"Нужен список разрешённых правок.")
        if book is not None:check_edit.expected_bytes(literal(book.db,book.node(t["source"])),t,"utf-8")

def validate_pair(book,name,t):
    """Reject mechanically disjoint conditions on the very same property."""
    def counts(r):
        if r["mode"]=="absent":return 0,0
        if r["mode"]=="contains":return 1,None
        if r["mode"]=="count":return r["number"],r["number"]
    def compatible(a,b):
        u,v=a["mode"],b["mode"]
        aa,bb=counts(a),counts(b)
        if aa and bb and a['value']==b['value']:
            return (aa[1] is None or aa[1]>=bb[0]) and (bb[1] is None or bb[1]>=aa[0])
        if u=="equals" and bb:
            n=a["value"].count(b["value"])
            return bb[0]<=n and (bb[1] is None or n<=bb[1])
        if v=="equals" and aa:return compatible(b,a)
        if u!=v:return True
        if u=="equals":return a["value"]==b["value"]
        if u=="amount" and a["line"]==b["line"] and a["unit"]==b["unit"]:return check_answer.rational(a["value"])==check_answer.rational(b["value"])
        if u in ("row","set_total") and a.get("delimiter",",")==b.get("delimiter",","):
            if u=="row" and all(a[k]==b[k] for k in ("id","field","column")):return a['value']==b['value']
            if u=="set_total" and all(a[k]==b[k] for k in ("field","quantity","price")):return verify_result.number(a['value'])==verify_result.number(b['value'])
        return True
    for k,node in book.nodes.items():
        if k==name or node["role"]!="issue" or not node["active"]:continue
        other=node["test"]
        if other["target"]==t["target"]:
            need(compatible(t,other),"Взаимоисключающие условия · "+k+" и "+name+". Уточни действующее решение, сохрани историю изменения.")

def table(s,sep):
    rows=csv.reader(io.StringIO(s,newline=""),delimiter=sep,strict=True)
    head=next(rows,[])
    need(len(head)>0 and all(x.strip() for x in head) and len(set(head))==len(head),"Нужны разные непустые заголовки таблицы.")
    found=[]
    for row in rows:
        need(len(row)==len(head),"Нарушена ширина таблицы.")
        found.append(dict(zip(head,row)))
    need(found,"Нет строк для сравнения.")
    return found

def binding_gaps(phrase,specs,name):
    """Independent columns and a matching grand total do not prove a correspondence."""
    s=phrase.casefold().replace("ё","е")
    table_modes={"row","set_total","items","related_rows"}
    if not any(r['property'] in table_modes for r in specs):return []
    if not re.search(r"\b(?:для кажд\w+|по кажд\w+|по код\w*|для обоих|на кажд\w*|привязк\w*|сохран\w+ связ\w+|соответств\w+ (?:код|пол|ключ|артикул)|per (?:key|code|sku)|each (?:code|key|sku)|preserve (?:the )?mapping)",s):return []
    groups=defaultdict(set)
    totals=set()
    for r in specs:
        if r["property"]=="items" and r.get("field"):groups[r["source"]].add((r["field"],r["other_field"]))
        if r["property"]=="set_total":totals.update([r["field"],r["price"],r["quantity"]])
    full={r["source"] for r in specs if r["property"] in ("bytes","copy") or (r["property"]=="items" and "field" not in r)}
    matches=[r for r in specs if r["property"]=="related_rows"]
    gaps=[]
    for src,cols in groups.items():
        if src in full or len(cols)<2:continue
        if not any(x["source"]==src and cols<=set(zip(x["fields"],x.get("other_fields",x["fields"]))) for x in matches):
            gaps.append("Раздельные столбцы не подтверждают связь с ключом. Сопоставь всю строку через related_rows · "+name+" ← "+src)
    if totals and not full:
        if not any(totals<=set(x.get("other_fields",x["fields"])) for x in matches):
            gaps.append("Сумма не подтверждает связь количества и цены с каждой позицией. Сверь исходные строки через related_rows · "+name)
    return gaps

def compare_bound(source,result,t):
    fields=t["fields"];mapped=t.get("other_fields",fields)
    numeric=set(t.get("numeric",[]));sz=t.get("key_size",1)
    def normalize(text,keys,delimiter,role):
        rows=table(text,delimiter);records=Counter();seen=set()
        missing=[x for x in keys if x not in rows[0]]
        if missing:return None,role+" · нет полей "+", ".join(missing)
        for pos,row in enumerate(rows,2):
            values=tuple(row[k] for k in keys)
            code=values[:sz];data=list(code)
            where=role+" · строка "+str(pos)
            if any(not x.strip() for x in code):return None,where+" · пустой ключ."
            if t["unique"] and code in seen:return None,where+" · повтор ключа "+", ".join(x[:90] for x in code)+"."
            seen.add(code)
            for k,val in zip(fields[sz:],values[sz:]):
                if not val.strip():
                    if not t.get("allow_blank"):return None,where+" · нет значения поля "+k+"."
                    data.append(None)
                elif k in numeric:
                    try:
                        if len(val)>200:return None,where+" · число превышает допустимую длину поля "+k+"."
                        data.append(verify_result.number(val))
                    except (ArithmeticError,ValueError):
                        return None,where+" · проверь числовое поле "+k+"."
                else:data.append(val)
            records[tuple(data)]+=1
        return records,None
    x,error=normalize(source,fields,t.get('delimiter',','),'Основание')
    if error:return False,error
    y,error=normalize(result,mapped,t.get('other_delimiter',t.get('delimiter',',')),'Результат')
    if error:return False,error
    def describe(diff):
        return " · ".join(", ".join(k+"="+("пусто" if v is None else str(v)[:70]) for k,v in zip(fields,row))[:240]+" × "+str(n) for row,n in list(diff.items())[:3])
    if x==y:return True,"Связи по ключу и кратность совпали. Строк · "+str(sum(x.values()))+"."
    return False,"Совпало полных строк "+str(sum((x&y).values()))+" из "+str(sum(x.values()))+". Недостаёт · "+(describe(x-y) or "нет")+". Лишние · "+(describe(y-x) or "нет")+"."

def check_contents(b,t):
    mode=t["mode"];out=b.node(t["target"],("result",));origin=b.node(t["source"],("source",)) if "source" in t else None
    if mode=="bytes":
        one=hash_file_from_db(b.db,out["sha"]);two=hash_file_from_db(b.db,origin["sha"])
        return one==two,"SHA-256 результата "+one+" · основания "+two
    raw=literal(b.db,out)
    if mode=="bounded":
        target=check_edit.expected_bytes(literal(b.db,origin),t,"utf-8")
        idx=next((i for i,(x,y) in enumerate(zip(target,raw)) if x!=y),min(len(target),len(raw)))
        return raw==target,("Изменены только заданные фрагменты." if raw==target else "Первое несовпадение с допустимой правкой на байте "+str(idx+1)+".")
    s=raw.decode("utf-8-sig")
    need("\0" not in s,"Для двоичного формата нужен другой способ проверки.")
    if mode in ("copy","equals"):
        wanted=t["value"] if mode=="equals" else literal(b.db,origin).decode("utf-8-sig")
        need(bool(wanted.strip()),"Пустой эталон нельзя принять за результат.")
        if s==wanted:return True,"Текст совпал с эталоном, включая пробелы и переносы."
        diff=check_answer.difference(wanted,s)
        def fmt(v):return v.get('code','конец текста')
        return False,"Позиция "+str(diff["position"])+" · требуется "+fmt(diff['expected'])+", получено "+fmt(diff['observed'])+"."
    if mode in ("contains","absent","count"):
        n=s.count(t["value"])
        needed=str(t['number']) if mode=='count' else "хотя бы 1" if mode=='contains' else "0"
        ok=(n==t['number']) if mode=='count' else (n>0 if mode=="contains" else n==0)
        return ok,"Вхождений · "+str(n)+", требуется "+needed+"."
    if mode=="amount":
        v=check_answer.check(dict(answer=s,quantities=[dict(line=t["line"],unit=t["unit"],expected=t["value"])]))
        return v["ok"],"Строка "+str(t['line'])+" · "+t["value"]+" "+t["unit"]+(" подтверждено." if v["ok"] else " не подтверждено.")
    if mode=="related_rows":
        original=literal(b.db,origin).decode("utf-8-sig")
        return compare_bound(original,s,t)
    if mode in ("items","pairs"):
        original=literal(b.db,origin).decode('utf-8-sig')
        if mode=="items":
            def values(text,field,sep):
                values=([r[field] for r in table(text,sep)] if field else text.splitlines())
                need(all(x.strip() for x in values),"Найден пустой ключ.")
                return Counter(values)
            x=values(original,t.get("field"),t.get("delimiter",","))
            y=values(s,t.get("other_field"),t.get("other_delimiter",","))
        else:
            def ends(raw):
                result=Counter()
                for line in raw.splitlines():
                    p=line.split()
                    need(len(p)==2,"В каждой строке нужны два имени вывода.")
                    result[tuple(p if t["directed"] else sorted(p))]+=1
                return result
            x=ends(original);y=ends(s)
        need(x,"Источник не содержит ни одной позиции для проверки.")
        def sample(d):
            return ", ".join(((" → " if t.get("directed") else " ↔ ").join(x) if type(x) is tuple else x)[:90]+" × "+str(n) for x,n in list(d.items())[:4])
        return x==y,"Совпало "+str(sum((x&y).values()))+" из "+str(sum(x.values()))+". Недостаёт "+str(sum((x-y).values()))+" "+sample(x-y)+". Лишнее "+str(sum((y-x).values()))+" "+sample(y-x)+"."
    if mode in ("row","set_total"):
        rows=table(s,t.get("delimiter",","))
        need(all(t['field'] in r and r[t['field']].strip() for r in rows),"В таблице потеряно поле ключа.")
        if mode=="row":
            entries=[r for r in rows if r[t['field']]==t['id']]
            if len(entries)!=1:return False,"Совпало строк по ключу · "+str(len(entries))+". Нужна одна."
            need(t["column"] in entries[0],"Не найдена колонка значения.")
            actual=entries[0][t["column"]]
            return actual==t["value"],"Строка "+t["id"]+" · "+t["column"]+" · получено «"+actual[:150]+"»."
        from decimal import Decimal,localcontext,Inexact
        with localcontext() as ctx:
            ctx.prec=400;ctx.traps[Inexact]=True
            total=Decimal(0);unknown=[];zeros=0
            need(t["quantity"] in rows[0] and t["price"] in rows[0],"Нет колонок количества или цены.")
            for r in rows:
                amount=verify_result.number(r[t["quantity"]])
                if not r[t["price"]].strip():
                    unknown.append(r[t["field"]]);continue
                price=verify_result.number(r[t["price"]])
                if not price:zeros+=1
                total+=amount*price
            if unknown:return False,"Итог открыт. Известная сумма "+str(total)+". Нет цены · "+", ".join(q[:60] for q in unknown[:5])+". Нулевых цен · "+str(zeros)+"."
            return total==verify_result.number(t['value']),"Итог "+str(total)+" · ожидалось "+t["value"]+" · нулевых цен "+str(zeros)+"."
    raise ValueError("Для действия в приложении требуется отдельное свидетельство.")

def batch(a):
    """Apply related actions in a single transaction. Record negative checks as observations."""
    require_fields(a,'archive op token actor revision steps','')
    need(a['op']=='batch' and type(a['steps']) is list and 1<=len(a['steps'])<=32,"Передай от 1 до 32 действий одного дела.")
    key(a['token']);p=local_path(a['archive'])
    need(type(a['revision']) is int and a['revision']>=0,"Нужна актуальная редакция.")
    steps=a['steps']
    for i,step in enumerate(steps):
        need(isinstance(step,dict) and step.get('op') in WRITE and step['op'] not in ('seal','pause','continue') and (step['op']!='create' or not i),
             "В группе допускается одна начальная команда create. Паузу, продолжение и выпуск запиши отдельно.")
        need(not (step.keys()&{'archive','actor','revision','token','steps'}),"Все действия группы относятся к одному архиву, автору и редакции.")
    start=steps[0]['op']=='create'
    whole=sha(encode(dict(steps=steps,actor=a['actor'])))
    keys=['g-'+sha(encode([a['token'],i])) for i in range(len(steps))]
    results=[]
    with store.connect(p,write=True,create=start and not p.exists()) as db:
        b=Book(db,p,loading=not(start and not db.execute("select 1 from events").fetchone()))
        before=b.rev
        existing=db.execute("select seq,request from events where token=?",(keys[0],)).fetchone()
        if existing:
            need(whole==existing[1],"Код группы уже использован для другого набора операций.")
            results=b.log[existing[0]-1:existing[0]-1+len(steps)]
            need([e['token'] for e in results]==keys and all(e['request']==whole for e in results),"Нарушена история операций группы.")
            for step,e in zip(steps,results):
                if step['op']=='capture':
                    need(hash_file(relative(b.root,step['file']))==e['body']['sha'],"Файл изменился после первой записи группы. Перечитай дело.")
        else:
            need(before==a['revision'],"Редакция изменилась. Сначала прочти resume.")
            for i,step in enumerate(steps):
                arg=dict(**step,archive=str(p),actor=a['actor'],revision=b.rev,token=keys[i])
                if 'receipt_step' in arg:
                    n=arg.pop('receipt_step')
                    need(type(n) is int and 1<=n<=len(results) and results[n-1]['kind']=='capture' and arg['op'] in ('accept','decline') and 'receipt' not in arg,
                         "Укажи номер шага регистрации исходника внутри этой группы.")
                    arg['receipt']=results[n-1]['seq']
                try:
                    op=define(arg)
                    body=b.action(arg)
                    e=store.insert(db,b.rev,b.last,keys[i],whole,a['actor'],op,body)
                    b.apply(e);b.verify_graph()
                except (ValueError,TypeError,KeyError,OSError) as exc:
                    raise ValueError("Шаг "+str(i+1)+". Изменения группы отменены. "+str(exc)) from None
                results.append(e)
        return dict(op="batch",case_id=b.case,filename=p.name,revision=b.rev,previous_revision=before,
                    events=results,duplicate=bool(existing),recorded=b.recorded(),failed=[x['body']['key'] for x in results if x['kind']=='check' and not x['body']['passed']])

# Suggestions are advisory and never change the selected test, source or verdict.
METHODS={
 "equals":("only","Сопоставь весь ответ. Добавь один посторонний знак и проверь отказ."),
 "copy":("patch","Сверь полный текст с выбранным основанием. Проверь замену одной похожей буквы."),
 "bytes":("basis","Сопоставь с принятыми байтами, включая кодировку и переносы. Испытай изменение одного байта."),
 "bounded":("patch","Проверь целевое вхождение и всё за его границами. Измени соседнее вхождение в контрольной копии."),
 "contains":("obligation","Ищи обязательный фрагмент. Отдельно установи, разрешены ли отличия за его пределами."),
 "absent":("scope","Проверь запрещённый фрагмент и сохранность остальной обязательной части."),
 "count":("obligation","Подставь пропуск и дубликат с тем же общим числом. Отдельно проверь состав."),
 "items":("join","Поменяй одну запись на повтор. Если важны связи между полями, проверь и их через related_rows."),
 "pairs":("graph","Сверь направления и повторы. Поменяй два конца при неизменном количестве пар."),
 "row":("assignment","Сверь позицию по ключу и колонке. Проверь, какую часть таблицы это оставляет без проверки."),
 "amount":("quantities","Сверь значение с единицей и исходной строкой. Испытай правильное число с неверной единицей."),
 "set_total":("recalc","Пересчитай сумму. Для связанных полей переставь цены между кодами с сохранением итога и проверь связи отдельно."),
 "related_rows":("assignment","Переставь связанные значения при том же составе колонок. Проверь также разрешённое представление чисел."),
 "route":("graph","Разорви промежуточный стык, сохрани концы и число участков. Повтори проверку на целом пути."),
 "viewport":("overlap","Проверь элементы на целевых экранах. Убедись, что выход за границу и скрытое переполнение обнаруживаются."),
}
def method_plan(book,a):
    """One bounded page of suggested actions. Does not read the delivery, write events or count approvals."""
    import specialists,review
    one=a.get("key")
    if one:need(one in book.contract,"Для этого ключа нет действующего требования. Сверь перечень через requirements.")
    specs=[r["spec"] for key,r in book.contract.items() if not one or key==one]
    view=page(specs,a,6)
    result=[]

    for spec in view["records"]:
        key=spec["key"];mode=spec["property"]
        node=book.nodes.get(key,{})
        assigned=node.get("role")=="issue" and node.get("active",False)
        if not assigned:node={}
        prompt=spec.get("action") or spec.get("clause") or node.get("criterion") or ""
        summary=dict(key=key,place=spec["place"],property=mode,assigned=assigned,target=spec["target"],aim=prompt,
                     method_ids=[],declared=node.get("expert",""),sources=[],experience=[])
        if spec.get("source"):summary["source"]=spec["source"]
        if not book.pause:
            if mode in METHODS:
                k,text=METHODS[mode]
                summary.update(method_ids=[k],check=text)
            else:
                fields=dict(place=spec["place"],text=node.get("text") or spec.get("clause",""),criterion=node.get("criterion",""),
                            test=dict(action=prompt),expert=node.get("expert",""))
                found=specialists.recall(review.registry(),"Проверь",fields,(),book.goal) or {}
                methods=[v[0] for v in found.get("choices",[]) if v[2]!="tentative"]
                summary.update(method_ids=methods,check="Сними исходное состояние, выполни действие и сверь наблюдение по этому месту. Отдельно проверь версию результата.")
            if one:
                summary["sources"]=list(node.get("anchors",[]))
                summary["subject"]=" ".join(str(w)[:600] for w in (spec["place"],prompt,node.get("criterion",""),node.get("text","")))
                for k in summary["method_ids"]:
                    for hit in related_examples(book,k,key):
                        if hit['key'] not in {x['key'] for x in summary["experience"]}:
                            summary["experience"].append({f:hit.get(f,"") for f in ("key","role","scope","exception")})
        result.append(summary)
    return {**view,"records":result,"paused":bool(book.pause),"detail":bool(one),"contract":book.contract_rev}

def plan_lines(z):
    if z["paused"]:
        yield "Явная пауза. Исполнение и подбор следующих действий приостановлены до решения владельца."
        return
    if not z["total"]:
        yield "Нет действующего перечня требований. Сначала сопоставь поручение с requirements."
        return
    import specialists,review
    methods=specialists.index()
    reg=specialists.augment(review.registry())
    yield "Требований · "+str(z["total"])+" · редакция № "+str(z["contract"])+". Это план. Статус подтверждений доступен в preflight. Проверки с внесением ошибок проводи только в отдельной тестовой копии."
    for row in z["records"]:
        name=row["key"]
        yield "• **"+safe(name,90)+"** · "+safe(row["place"],96)+" · "+row["property"]+" · "+safe(row["target"])+(" ← "+safe(row["source"]) if "source" in row else "")
        if row["aim"]:yield "Условие · "+safe(row["aim"],600 if z['detail'] else 150)
        if not row["assigned"]:yield "Проверка ещё не назначена. Перед выполнением свяжи требование с issue."
        ids=row["method_ids"]
        if not ids:yield "Недостаточно оснований для узкого выбора. Сверь объект и требуемый эффект через experts с guide=true."
        if row["declared"] and row["declared"] not in ids:yield "В деле указан "+safe(row["declared"])+". Сверь его применимость к этому месту."
        if not z['detail'] and ids:
            yield "Предлагаемые способы · "+", ".join(methods[k]['short']+" ("+k+")" for k in ids)
        if row["property"]!="observed" or z["detail"] or not ids:yield row["check"]
        if not z["detail"]:continue
        for k in ids:
            m=methods[k];source=reg["sources"][specialists.reference_for(k,row["subject"],row["property"])]
            yield "**"+m["title"]+"** ("+k+") · "+m["act"]
            yield "Как заметить пропуск · "+m["failure"]
            yield "Граница · "+m["exception"]
            yield "Источник метода · ["+source["id"]+"]("+review.original(source)+") · "+safe(source["locator"],145)
            yield safe(source["finding"],340)+" "+safe(source["limit"],285)
        if row["sources"]:yield from anchor_lines({"anchors":row["sources"]})
        for x in row["experience"]:
            yield "Связанный эпизод · "+safe(x["key"])+" · "+safe(x["scope"],155)+" · исключение · "+safe(x["exception"],140)
    if not z['detail']:
        yield "По одному месту открой case_read plan с key. Там указаны действия, ограничения и первоисточники."
    yield "Сверь перечень с поручением. Этот вызов ничего не проверяет в поставке. Записи дела не дают разрешения на действие."

def related_examples(book,expert,exclude=None):
    """Use a recorded episode once. Selection is a hint, never a new command."""
    if not expert:return []
    found=[];seen=set()
    for op in ("lessons","examples"):
        records=book.query(dict(op=op,expert=expert,limit=32))["records"]
        for item in records:
            if op=="lessons":
                if exclude and item.get("issue")==exclude:continue
                if item.get("changed_basis") or not item.get("current"):continue
                if not item.get("passed_at") and not item.get("observed"):continue
            if op=="examples" and not item.get("available"):continue
            ident=item.get("issue") or item["key"]
            if ident in seen:continue
            seen.add(ident);found.append(item);break
    return found

def practice(archive,expert):
    path=local_path(archive)
    with store.connect(path) as db:
        b=Book(db,path)
        return [] if b.pause else related_examples(b,expert)

def addresses(book,text):
    """Match only known object labels. Quoted passages are not instructions."""
    import review
    objects={k:v["place"] for k,v in book.nodes.items() if v["active"] and v["role"]=="issue"}
    known={" ".join(review.norm(x).split()) for row in objects.items() for x in row}
    raw=review.norm(text)
    # Quoted registered labels can identify an object. Ignore any surrounding quoted text,
    # code blocks, decorative URLs, and labels presented as excerpts or examples.
    def quoted(m):
        q=" ".join(m[0][1:-1].strip().split())
        prefix=raw[:m.start()]
        if q in known and not re.search(r"\b(?:цитат\w*|пример\w*|содержит|написано|надпись|фраз\w*|строк\w*)\s*[:—-]?\s*$",prefix):return " "+q+" "
        return " "
    raw=re.sub(r'«[^»]+»|„[^“”]+[“”]|“[^”]+”|"[^"\n]+"|[‘][^’]+[’]|\x60[^\x60\n]+\x60',quoted,raw)
    msg=review.instruction(raw)
    ordinal="перв втор трет четверт пят шест седьм восьм девят десят одиннадцат двенадцат тринадцат четырнадцат пятнадцат шестнадцат семнадцат восемнадцат девятнадцат двадцат".split()
    def canon(s):
        s=" ".join(review.norm(s).split())
        def number(m):
            radix=m[1].casefold()
            return ("лист" if radix.startswith("лист") else "страница" if radix.startswith("стр") else "пункт")+" "+str(int(m[2]))
        s=re.sub(r"\b(лист(?:е|а|у|ом|ы)?|страниц[аеуы]|стр\.?|пункт(?:е|а|у|ом)?)\s*(?:no|n|#|номер)?\s*([0-9]{1,6})\b",number,s)
        if re.search(r"\b(?:лист|страниц|пункт)",s):
            def written(m):
                n=ordinal.index(m[1])+1
                return ("лист" if m[2].startswith("лист") else "страница" if m[2].startswith("стр") else "пункт")+" "+str(n)
            s=re.sub(r"\b("+"|".join(ordinal)+r")(?:ий|ый|ой|ье[мй]|ий|ого|ого|ая|ей|ом|ому|ом|ый|ую|ье|ьего|ьему|ья|ью|ое|я|ой)\s+(лист\w*|страниц\w*|пункт\w*)\b",written,s)
        return s
    def bounded(name):
        q=canon(name)
        if len(q)<2:return None
        pat=re.escape(q)
        if len(q)>4 and re.fullmatch(r"[а-я]+[аыяиь]",q):
            pat=re.escape(q[:-1])+r"(?:а|у|е|ы|и|о|ой|ою|ью|ь|я|ю|ам|ами|ах|ям|ями|ях|ей|ов|ом|ем)?"
        return re.compile(r"(?<!\w)"+pat+r"(?!\w)")
    chunks=re.split(r"[,!?.;\n]+|\s+(?:но|зато|а сейчас|затем)\s+",canon(msg))
    avoid=re.compile(r"\b(?:не (?:трогай|трогать|исправляй|проверяй|меняй|бери|нуж|надо|нужно)|оставь|отложи|потом|пропусти|кроме|исключи|не трогать|позже|do not touch|skip)\b")
    pos=set();places=set();excluded=set()
    for name,place in objects.items():
        for label,out in ((name,pos),(place,places)):
            pat=bounded(label)
            if not pat:continue
            for part in chunks:
                if not pat.search(part):continue
                if avoid.search(part) and not re.search(r"\bничего не меняй",part):excluded.add(name)
                else:out.add(name)
    pos-=excluded;places-=excluded
    both=pos&places
    return (both if both and (pos<=places or places<=pos) else pos|places),excluded

def review_scope(request):
    """Scope and permission are independent. A report about all objects can be read-only."""
    import review
    s=review.norm(review.instruction(request))
    def has(pattern):return bool(re.search(pattern,s))
    forbid=has(r"\b(?:ничего не (?:меняй|исправляй|трогай|редактируй)|без (?:изменений|правок|редактирования)|пока не (?:изменяй|правь|трогай)|только (?:объясни|опиши|поясни|ответь)|do not (?:change|edit)|explain only|read.only)\b")
    work=has(r"(?<!не )\b(?:исправь|измени|переделай|сделай|внеси|поменяй|добавь|доделай|проверь|перепроверь|сверь|устрани|опубликуй|отправь|передай|обнови|почини|замени|fix|apply|change|update|deliver|send|run)\b")
    progress=has(r"\b(?:что (?:еще |уже )?(?:осталось|готово|не (?:проверено|закрыто|доделано)|открыто)|сколько (?:еще )?(?:осталось|проверено|сделано)|(?:да[йи]|покажи|како[йв]|сообщи|уточни|скажи)(?: мне)?(?: только)?(?: сейчас)? (?:текущий )?(?:статус|состояние|прогресс|остаток|ход работы)|(?:все|всё) ли (?:замечания|условия|пункты|требования|проверено|готово|закрыто)|готов\w* ли|(?:уже )?можно (?:ли )?(?:уже )?(?:отда|выда|переда|показ|публикова|выпуска|выпусти|сда|отправ)\w*|what.s (?:left|pending|the status)|are (?:all |we |the )|is (?:it|the package) ready)\b") or bool(re.fullmatch(r"(?:ну |уже )?(?:готово|статус|прогресс|как (?:там )?дела|на каком (?:мы )?этапе)[?.! ]*",s))
    ask=forbid or (not work and (progress or bool(re.match(r"^(?:объясни|поясни|почему|зачем|ответь|опиши|расскажи)\b",s))))
    whole=has(r"\b(?:весь|все|по всем|всем|всю|всего|всей|всему|кажд\w*) (?:комплект|выпуск|результат|услови|замечани|проверк|требовани|пункт|заказ|задач|претензи|работ|поставк|дел[оуеа]|файл)\w*|\b(?:whole (?:release|package)|all (?:issues|requirements|deliverables))\b")
    handoff=has(r"\b(?:финальн\w* (?:проверк|сверк|приемк|контрол|обзор)\w*|итогов\w* (?:проверк|сверк|контрол)\w*|перед (?:выдач|показ|сдач|выпуск|передач|публикац|отправк)\w*|готов\w* (?:ли |к )?(?:отда\w*|переда\w*|выда\w*|комплект|заказ|результат)|final (?:check|review|delivery)|before (?:shipping|delivery|handoff))\b")
    restricted=has(r"\b(?:(?:только|лишь|only|just) (?!статус\b|состояни|перечисли\b|расскажи\b|объясни\b|ответь\b|поясни\b|покажи\b|сообщи\b|список\b|status\b|explain\b)|ничего (?:кроме|за пределами)|сейчас один|не (?:проверяй|трогай) (?:весь|все)|не (?:весь|все) (?:выпуск|комплект|файлы)|not the whole\b)")
    narrow=has(r"\b(?:на (?:этом |одном )?(?:листе|экране|рисунке)|в (?:этой |одной )?(?:строке|ячейке|вкладке|таблице)|по (?:этому |одному )?(?:листу|пункту|замечанию|файлу)|по этой (?:задаче|строке|вкладке))\b")
    return dict(question=ask,restricted=restricted or narrow,all=(whole or handoff or progress) and not restricted and (whole or not narrow),
                explicit=(whole or handoff) and not restricted)

def full_review(request):
    return review_scope(request)["all"]

def progress_lines(progress,expanded=False,question=False):
    """Convey coverage, not a seal. The real output must still survive preflight."""
    p=progress
    if not p["total"]:
        yield "Список свойств поручения не задан. Общую готовность установить нельзя."
        return
    line="По всему делу подтверждено свойств · "+str(p["confirmed"])+" из "+str(p["total"])
    if p["manual"]:line+=" · по сообщениям проверяющего "+str(p["manual"])
    if p["unassigned"]:line+=" · без назначенной проверки "+str(p["unassigned"])
    yield line+"."
    if p["expected_manual"]==p["total"]:
        yield "Все проверки основаны на наблюдениях. Проверяющий отвечает за их достоверность."
    if expanded:
        if p["unresolved"]:yield "Открыто · "+str(p["unresolved"])+". До передачи нужна сверка внешнего результата через case_read preflight."
        else:yield "Охват свойств не подтверждает выдачу. Состояние внешних файлов и оснований доступно в case_read preflight."
        if p["unresolved"] and p["expected_manual"] and not question:
            yield "Для каждого действия нужны место, наблюдаемый эффект и подтверждение. Промежуточный показ обозначь прямо."
        status={"unassigned":"без проверки","incomplete":"не покрыто",**STATUS}
        for q in p["outstanding"]:
            yield "• "+safe(q['key'],84)+" · "+safe(q['place'],66)+" · "+safe(q['action'],104)+" · "+status.get(q['status'],"открыто")
    elif p["unassigned"]:
        for r in p["first_missing"]:
            yield "Без проверки · "+safe(r["key"])+" · "+safe(r["place"],65)+" · "+safe(r["action"],84)
        if p["unassigned"]>len(p['first_missing']):yield "Весь перечень и пропуски доступны через case_read requirements."
def match_list(book,remarks,excluded=()):
    """Bind each numbered place independently. Titles are references, never approvals."""
    import review
    def norm(s):return " ".join(review.norm(s).split()).strip()
    objects={}
    for k,node in book.nodes.items():
        if node["role"]=="issue" and node["active"]:
            objects[k]=(node["place"],node["criterion"],node)
    for k,d in book.contract.items():
        if k not in objects:
            spec=d['spec']
            objects[k]=(spec['place'],spec.get("action") or spec.get("clause") or "",None)
    indexes=[defaultdict(set) for _ in range(3)]
    for k,(place,criterion,_) in objects.items():
        name=norm(place)
        if name and norm(criterion):
            for d in (". ",": "," — "," · "," - "," "):indexes[0][name+d+norm(criterion)].add(k)
        if name:indexes[1][name].add(k)
        indexes[2][norm(k)].add(k)
    output=[]
    for n,raw in enumerate(remarks,1):
        mass=norm(review.instruction(raw))
        exact=norm(raw)
        found=set(indexes[0].get(exact,()))
        authority='record' if found else ''
        if not found and mass:
            # A leading label is more specific than a comparison anywhere later in the phrase.
            heads=[mass]+[mass[:m.start()]for m in re.finditer(r'(?:[.:]\s+|\s+[—·-]\s+|\s*\n)',mass)]
            for index in (indexes[2],indexes[1]):
                for label in sorted(heads,key=len,reverse=True):
                    if label in index:
                        found=set(index[label]);authority='address'
                        break
                if found:break
        if not found and mass:
            found,_=addresses(book,raw)
            authority='address'
        item=dict(number=n,key=None,place="",kind="unknown",methods=[])
        if len(found)>1:item["kind"]="ambiguous"
        if len(found)==1:
            k=next(iter(found))
            place,criterion,node=objects[k]
            if k in excluded:item['kind']='excluded'
            else:
                item.update(key=k,place=place,kind=authority,assigned=node is not None,criterion=criterion)
                if k in book.contract and authority=='record':
                    spec=book.contract[k]['spec']
                    if spec['property'] in METHODS:item['methods']=[METHODS[spec['property']][0]]
                    else:
                        import specialists
                        focus=specialists.recall(review.registry(),"Проверь",node or dict(place=place,criterion=criterion),(),book.goal)or{}
                        item['methods']=[row[0]for row in focus.get('choices',[]) if row[2]!='tentative']
        output.append(item)
    return output

def list_lines(state,question):
    rows=state["links"]
    count=sum(bool(r['key'])for r in rows)
    yield "Связано с делом · "+str(count)+" из "+str(len(rows))+". Список относится к местам, подтверждения учитываются отдельно."
    p=state['list_progress']
    yield "Подтверждено по всему делу · "+str(p["confirmed"])+" из "+str(p["total"])+". Состояние поставки · case_read preflight."
    for r in rows:
        msg=str(r["number"])+". "
        if r['key']:
            suffix=" · без назначения" if not r["assigned"] else ""
            if r["methods"] and not question:suffix+=" · "+", ".join(r["methods"])
            yield msg+safe(r["key"],64)+" · "+safe(r["place"],48)+suffix
        else:
            issue={"excluded":"исключено поручением","ambiguous":"несколько совпадений"}.get(r["kind"],"место не установлено")
            yield msg+issue+". Сверь исходное сообщение и перечень требований." if not question else msg+issue+"."
    if question:yield "Просмотр не меняет дело или рабочие файлы."
    else:yield "Для подробностей по конкретному адресу используй case_read plan с key. Не применяй назначение одного пункта к соседним."

def focus_review(archive,request,requested=None,question=False,prior="",remarks=()):
    """Read the whole index, resolve the requested subject first, return one consistent snapshot."""
    path=local_path(archive)
    with store.connect(path) as db:
        b=Book(db,path)
        scope=review_scope(request)
        question=question or scope["question"]
        options,excluded=addresses(b,request)
        entire=scope["all"] and (scope["explicit"] or not (requested or options or excluded))
        state=b.resume(dict(limit=max(1,len(b.nodes)),_all_properties=entire))
        result=dict(case_id=b.case,revision=b.rev,op="resume",paused=b.pause,total=state["total"],pending=bool(state["pending"]),changes=bool(state["changes"]),next_step=state['next_step'])
        if b.pause:return result
        if entire:result['overview']=state['progress']
        if requested:key(requested)
        import review
        if requested and (requested in excluded or options and requested not in options):
            result["notice"]="Ключ "+requested+" расходится с прямо названным местом или ограничением. Сверь исходное сообщение и коды в case_read resume."
            return result
        if remarks and not scope['restricted']:
            links=match_list(b,remarks,excluded)
            if len(links)>1 or any(r["key"] for r in links):
                result.update(links=links,list_progress=state["progress"])
                if not requested:
                    if not entire or {r['key'] for r in links if r['key']}==set(b.contract):
                        result.pop("overview",None)
                    result["next_step"]="Разбери пункты по отдельности. Сверь состав с поручением."
                    return result
        if not options and not excluded and not requested and prior and review.follow_up(request):
            prior_options,_=addresses(b,prior)
            if len(prior_options)==1:options=prior_options
        first=state['records'][0]['key'] if state['records'] else None
        unknown_sheet=not options and bool(re.search(r"\b(?:лист|страниц|пункт)\w*\s*(?:№|no|#)?\s*\d",request,re.I))
        if not requested and entire and not excluded and not unknown_sheet and len(options)!=1:
            result["next_step"]="Сверь открытые свойства с исходным поручением и фактически выданной версией." if not question else "Перечисли подтверждённое и открытое без изменений."
            return result
        if not requested and (len(options)>1 or (not options and (len(state["records"])>1 or excluded or unknown_sheet))):
            choices=[r for r in state["records"] if r["key"] not in excluded and (not options or r["key"] in options)]
            labels=[r["key"]+" ("+r["place"][:52]+")" for r in choices[:5]]
            result["notice"]="Сверь место по исходному сообщению и case_read resume. "+("Возможные места · "+", ".join(labels)+". " if labels else "")+"Передай подходящий key для каждого места. Уточни у владельца, только если различие нельзя установить по материалам."
            return result
        name=requested or (next(iter(options)) if options else first)
        if not name:return result
        if name in b.contract and (name not in b.nodes or b.nodes[name]["role"]!="issue" or not b.nodes[name]["active"]):
            spec=b.contract[name]["spec"]
            result["notice"]=name+" · "+safe(spec["place"],80)+". Для этого требования нет действующей проверки. "+("Подтверждённого результата пока нет." if question else "Сверь свойство в case_read requirements и назначь проверку через issue.")
            return result
        row=b.query({"op":"show","key":name})
        task=row["node"]
        need(task["role"]=="issue" and task["active"],"Нужен код действующего замечания из resume.")
        if not options and not requested and len(state["records"])>1 and not review.follow_up(request):
            result["notice"]="Нельзя однозначно определить место. Сверь через case_read resume активные записи и укажи key."
            return result
        result.update(node=task,project=b.goal,focus=name,resolved=bool(options),status=row['status'],check=row.get('last_check'),
                      refs=b.query(dict(op="basis",key=name,limit=3)),practice=related_examples(b,task.get('expert',''),name))
        status=row['status']
        lead=name+" · "+task["place"]+". "
        if question:action="Объясни основание и предел проверки. Ничего не меняй."
        elif status=="pass":action="Условие проверено на текущей версии. Сверь новое замечание с прежним наблюдением."
        elif status=="external" or row["changes"]:action="Сначала сверь изменившиеся файлы по этому месту."
        elif status=="stale":action="Проверь действующий источник и повтори зависимую проверку."
        elif status=="failed":
            action=("Отказ повторился. Проверь предположение и измени подход к исправлению." if row['last_check'].get("repeated") else "Найди причину воспроизведённого отказа и повтори проверку после исправления.")
        else:action="Сопоставь требование с фактическим результатом."
        result["next_step"]=lead+action
        return result

def execute(a):
    if isinstance(a,dict) and a.get("op")=="batch":return batch(a)
    op=define(a);p=local_path(a["archive"])
    if op=='backup':return dict(op=op,**store.backup(p,a["destination"]))
    create=op=="create"
    sha_input=sha(encode({k:v for k,v in a.items() if k not in ("archive","token","revision")}))
    with store.connect(p,write=op in WRITE,create=create and not p.exists()) as db:
        b=Book(db,p,loading=not(create and not db.execute('select 1 from events').fetchone()))
        before=b.rev
        replay=False
        if op in WRITE:
            row=db.execute("SELECT seq,request FROM events WHERE token=?",(a["token"],)).fetchone()
            if row:
                need(row[1]==sha_input,"Этот номер операции относится к другому действию. Прочти историю.")
                # The original request captured a specific file, not a permission
                # to treat later bytes as already recorded under the same token.
                e=b.log[row[0]-1];replay=True
                if op=="capture":need(hash_file(relative(b.root,a["file"]))==e["body"]["sha"],"Под прежним именем теперь другие данные. Нужна новая операция.")
                if op=="seal":need(e["seq"]==b.rev and b.preflight()["ready"],"Этот выпуск уже был зафиксирован. Сверь текущую редакцию через preflight.")
            else:
                need(a["revision"]==b.rev,"Редакция изменилась. Прочти resume, сопоставь новые решения и повтори только недостающее.")
                need(op!="create" or b.rev==0,"Дело уже есть. Начни с resume.")
                body=b.action(a)
                e=store.insert(db,b.rev,b.last,a["token"],sha_input,a["actor"],op,body)
                b.apply(e);b.verify_graph()
            obj=dict(event=e,duplicate=replay,recorded=b.recorded())
            k=e['body'].get("key")
            if k and k in b.nodes:
                obj["affected"]=[r["key"] for r in b.impact(k)[1:] if b.state(r["key"]) in ("stale","open","failed")]
        else:obj=b.query(a)
        return dict(op=op,case_id=b.case,filename=p.name,revision=b.rev,previous_revision=before,**obj)

ACTIONS={
 "plan":"Проверки по каждому месту",
 "batch":"Связанные действия учтены","requirements":"Покрытие поручения","contract":"Перечень требований закреплён",
 "basis":"Действующие основания","promote":"Свойства проверенного результата приняты как образец",
 "create":"Дело создано","capture":"Поступление сохранено","repair":"Вариант исправления сохранён в деле",
 "accept":"Решение владельца записано","decline":"Поступление отклонено","withdraw":"Решение отозвано",
 "issue":"Критерий зарегистрирован","cancel":"Замечание снято","decision":"Решение сохранено",
 "reopen":"Замечание открыто повторно","learn":"Наблюдение добавлено в опыт","retire":"Запись опыта отозвана",
 "check":"Проверка выполнена","pause":"Дело поставлено на паузу","continue":"Пауза снята",
 "seal":"Выпуск зафиксирован в деле","audit":"Целостность истории и вложений подтверждена",
 "backup":"Копия проверена","restore":"Вложение восстановлено","resume":"Продолжение работы",
 "preflight":"Приёмка выпуска","history":"Хронология дела","examples":"Принятые образцы",
 "lessons":"Проверенный опыт","show":"Карточка объекта","impact":"Связанные объекты",
 "recheck":"Повторное сравнение по файлам","compare":"Сопоставление поступлений"
}
def safe(value,cap=230):
    s=str(value).replace("\r","␍").replace("\n"," ↵ ").replace("\t","⇥")
    s=re.sub(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]","�",s)
    return re.sub(r"([\\\x60*_<>\[\]|])",r"\\\1",s[:cap])+("…" if len(s)>cap else "")
def anchor_ids(a,issue=None):
    """Only installed identifiers are stored. Resolve links against the local catalogue."""
    ids=a.get("anchors")
    if ids is None and issue and issue.get("anchors"):return issue["anchors"]
    if not ids and not a.get('expert'):return []
    import specialists
    if not ids:
        return specialists.index().get(a.get('expert'),{}).get("sources",[])[:2]
    import review,library
    g=specialists.augment(review.registry())
    for i in ids:
        if i not in g['rules'] and i not in g['sources']:
            publication=library.query(g,dict(id=i))
            need(publication['rows'][0]['id']==i,"Укажи идентификатор работы из library, с исходным регистром.")
    return ids

def anchor_lines(r):
    ids=r.get("anchors",[])
    if not ids:return
    import review,specialists,library
    g=specialists.augment(review.registry())
    seen=set()
    for k in ids:
        if k in g["rules"]:
            m=g["rules"][k]
            yield "Способ проверки · "+k+" · "+m['title']
            k=m["sources"][0]
        if k in seen:continue
        seen.add(k)
        if k in g["sources"]:
            src=g["sources"][k]
            yield "Основание метода · ["+safe(k)+"]("+review.original(src)+") · "+safe(src["locator"],120)
        else:
            try:paper=library.query(g,dict(id=k))['rows'][0]
            except (OSError,ValueError,sqlite3.Error):
                yield "В установленной библиотеке запись недоступна · "+safe(k)
                continue
            yield "Публикация · ["+safe(paper['id'])+"]("+paper['url']+") · "+safe(paper['label'])
    yield "Ссылки поясняют метод. Применимость и результат сверь по материалам задачи."

def headline(z):
    return "**"+ACTIONS[z['op']]+"**"+(" · редакция "+str(z["revision"]) if "revision" in z else "")
def status_text(v):
    title="Свидетельство проверяющего" if v['mode']=='observed' else "Сверка измерений" if v['mode'] in measurements.MODES else "Проверка данных"
    return title+" · "+("условие выполнено" if v['passed'] else "условие не выполнено")+" · "+safe(v['observation'],600)
def activity_lines(r):
    if not r or not r["total"]:return
    s="В деле · свойств "+str(r["total"])+" · проверок назначено "+str(r["assigned"])+" · с результатом "+str(r["checked"])
    if r['failed']:s+=" · с отказом "+str(r['failed'])
    yield s+"."
    if not r["checked"] and r["total"]==r["observed"]:
        yield "Пока есть только план наблюдений. Где можно, проверь данные напрямую. Для остальных действий сохрани отдельные свидетельства."
        yield "Подбери способы по местам через case_read plan. Для одного места передай key."
    if not r["files"]:yield "Внешний результат ещё не зарегистрирован. До выдачи нужны capture для результата, check и case_read preflight."
    else:yield "Перед показом сверь актуальные файлы и все свойства через case_read preflight."
def to_lines(z):
    op=z["op"]
    if op=="batch":
        if z['duplicate']:yield "Эта группа уже сохранена. Повторных изменений нет."
        if not any(e["kind"] in ("pause","seal") for e in z["events"]):yield from activity_lines(z.get("recorded"))
        for e in z['events']:
            b=e['body']
            yield "• № "+str(e['seq'])+" · "+ACTIONS[e['kind']]+(" · "+safe(b['key']) if b.get('key') else "")
            if e['kind']=='check':yield status_text(b)
        if z["failed"]:yield "Исправь и перепроверь · "+", ".join(map(safe,z['failed']))
        yield "Актуальные основания и остаток работы доступны через resume."
        return
    if op in WRITE:
        e=z["event"];r=e["body"];n=e["seq"]
        if z["duplicate"]:yield "Операция уже учтена под № "+str(n)+". Повторных изменений нет."
        yield "№ "+str(n)+" · "+safe(e["actor"])+(" · "+safe(r["key"]) if r.get("key") else "")
        if op=="create":yield "Задача · "+safe(r["goal"])
        if op in ("create","contract"):
            if r.get("requirements"):yield "Свойств из задания · "+str(len(r["requirements"]))+". Для проверки соответствия открой requirements."
            else:yield "До выпуска закрепи через contract свойства из задания отдельно от проверок."
            yield from activity_lines(z.get("recorded"))
        if op in ("capture","repair"):
            yield ROLES[r["role"]].capitalize()+" · "+safe(r.get("file") or "версия только в архиве")+" · "+str(r["size"])+" байт"
            yield "SHA-256 · "+r["sha"]
            if r.get("deduplicated"):yield "Байты уже есть в деле. Поступление записано отдельно."
            if r.get("pending"):yield "Основание не выбрано. Сверь место решения владельца и номер поступления."
            if op=="repair":yield "Повтори сравнение. Для выпуска восстанови вариант во внешний файл, зарегистрируй его и проверь."
        if op in ("accept","decline","promote"):
            yield "Поступление № "+str(r["receipt"])+" · "+safe(r["reason"])
            if r.get("scope"):yield "Принятые свойства · "+safe(r['scope'])+". Исключение · "+safe(r['exception'])
        if op in ("withdraw","cancel","retire","pause","continue","reopen"):yield safe(r["reason"])
        if op in ("decision","issue","learn"):
            yield safe(r.get("place",""))+" · "+safe(r["text"])
            if r.get("criterion"):yield "Как проверить · "+safe(r["criterion"])
            if r.get("scope"):yield "Где применимо · "+safe(r["scope"])+". Исключение · "+safe(r["exception"])
        if op=="check":
            yield status_text(r)
            if r["repeated"]:yield "Повторился тот же отказ без смены основы. Измени способ исправления."
            if not r["passed"]:yield "Вернись к указанному месту, затем перепроверь исправление и зависимые части."
        if op=="seal":
            yield "Результатов · "+str(len(r["files"]))+" · проверок · "+str(len(r["tests"]))
            yield "Фиксация внутренняя. Адресатам ничего не отправлено."
            if r["witnesses"]:yield "Проверки по сообщённым наблюдениям · "+", ".join(map(safe,r["witnesses"]))
        if z.get("affected"):yield "Требуют внимания · "+", ".join(map(safe,z["affected"][:16]))+((" и ещё "+str(len(z['affected'])-16)) if len(z["affected"])>16 else "")
        return
    if op=="resume":
        yield "Задача · "+safe(z["goal"],370)
        yield "**Дальше** · "+safe(z["next_step"],400)
        yield "Свойств из задания · "+str(z["requirements"])+" · замечаний к покрытию · "+str(z["gaps"])
        yield from progress_lines(z["progress"])
        if not z["paused"] and z["progress"]["unresolved"] and z["progress"]["expected_manual"]:
            yield "Способы по каждому требованию · case_read plan. Ни один совет ещё не подтверждает результат."
        yield "Назначено проверок · "+str(sum(z["counts"].values()))+" · пройдено "+str(z["counts"].get("pass",0))+" · требуют внимания "+str(z["total"])+"."
        if z['changes']:
            for item in z["changes"][:4]:yield "• "+safe(item)
            if len(z["changes"])>4:yield "Других изменений · "+str(len(z["changes"])-4)+". Открой preflight."
        if z["pending"]:
            yield "Ожидают решения владельца · "+str(len(z["pending"]))
            for x in z["pending"][:4]:yield "• № "+str(x['receipt'])+" · "+safe(x['key'])+" · "+safe(x['file'])
        for i in z['records']:
            yield "• "+safe(i['key'])+" · "+STATUS[i["status"]]+" · "+safe(i['place'],76)+" · "+safe(i['requirement'],120)
            yield "Проверка · "+safe(i['criterion'],140)
            if i['observation']:yield "Прошлый результат · "+safe(i['observation'],135)
        if z["decisions"]:
            yield "Основания для продолжения"
            for r in z['decisions'][:4]:
                yield "• "+safe(r["key"])+" · № "+str(r["rev"])+" · "+STATUS[r['status']]+" · "+safe(r["value"],92)+" · "+safe(r["place"],80)
            if z["decision_count"]>4:yield "Всего оснований · "+str(z["decision_count"])+". Для точной выборки открой basis по коду замечания."
    elif op=="plan":
        yield from plan_lines(z)
    elif op=="requirements":
        yield "Свойств · "+str(z["total"])+" · редакция требований № "+str(z["contract"])
        for item in z["records"]:
            r=item["spec"]
            yield "• "+safe(r["key"])+" · "+safe(r["place"])+" · "+r["property"]+" · "+safe(r["target"])+(" ← "+safe(r["source"]) if "source" in r else "")
            if r.get("clause"):yield "Фраза из поручения · "+safe(r["clause"],800)
            for k,src in item["bindings"].items():yield "Решение · "+safe(k)+(" · "+safe(src) if src else "")
            if r.get("outside"):yield "Остальные изменения · "+safe(r["outside"],384)
            for name in ("action","value","unit","field","column","line","id","number","directed","quantity","price","other_field","delimiter","other_delimiter"):
                if name in r:yield name+" · "+safe(r[name],440)
            if r["property"]=="related_rows":
                yield "Ключ · "+", ".join(map(safe,r["fields"][:r.get("key_size",1)]))+" · "+("уникальный" if r["unique"] else "с сохранением кратности")
                yield "Связи · "+", ".join(safe(x)+" → "+safe(y) for x,y in zip(r["fields"],r.get("other_fields",r["fields"])))
                if r.get("numeric"):yield "Сравни числа · "+", ".join(map(safe,r["numeric"]))
            for e in r.get("replacements",[])[:4]:yield "Замена · "+safe(e["old"],100)+" → "+safe(e["new"],100)
            if len(r.get("replacements",[]))>4:yield "Всего замен · "+str(len(r["replacements"]))+". Полный перечень хранится в деле."
            yield item["gap"] or "Проверено · № "+str(item["check"])
        for line in z["gaps"][:4]:yield "Уточни · "+safe(line)
    elif op=="basis":
        yield "Оснований · "+str(z["total"])
        for r in z["records"]:
            yield "• "+safe(r["key"])+" · "+STATUS[r['status']]+" · "+safe(r["owner"])+" · № "+str(r["rev"])
            yield safe(r.get('file') or r.get("text"),1800)+" · "+safe(r["place"])
            if r.get('reason'):yield "Решение · "+safe(r['reason'],640)
            if r.get('scope'):yield "Только · "+safe(r["scope"])+" · исключение · "+safe(r["exception"])
    elif op=="preflight":
        yield "Свойства задания · "+str(z['matched'])+" из "+str(z['requirements'])+" · редакция № "+str(z['contract'])
        yield "**"+("Заявленные условия выполнены." if z["ready"] else "Выпуск пока не подтверждён.")+"**"
        if "detail" in z:
            p=z["detail"]
            yield "Проверка всего дела. Причин отказа · "+str(p["total"])+". В этой части · "+str(len(p["records"]))+"."
            if p["next_offset"] is not None:yield "Ещё причины · case_read preflight · offset "+str(p["next_offset"])
            elif p["total"] and not p["records"]:yield "За концом списка. Начни с offset 0."
        elif not z["ready"] and z.get("progress"):
            for m in z["progress"]["outstanding"]:
                yield "Открыто · "+safe(m["key"])+" · "+safe(m["place"],80)+" · "+safe(m["action"],150)
        yield "Результатов · "+str(len(z['files']))+" · условий · "+str(z["total"])
        for name,r in z["files"].items():yield "• "+safe(name)+" · "+safe(r["file"])+" · "+r["sha"][:16]
        for line in (z["detail"]["records"] if "detail" in z else z['open']):yield "• "+safe(line)
        if z.get("measurements"):
            yield "По переданным измерениям · "+", ".join(map(safe,z["measurements"]))+". Сверены идентификаторы, хеш результата и значения. Происхождение и полноту самих измерений установи отдельно."
        if z["witnesses"]:
            yield "По сообщениям проверяющего · "+", ".join(map(safe,z["witnesses"]))+". Различных свидетельств · "+str(z["proof_files"])+". Программа сохраняет свидетельства. Их смысл проверяет человек или независимый инструмент."
            for ids in z["shared_proofs"]:yield "Общее свидетельство · "+", ".join(map(safe,ids))
        yield z["scope"]
    elif op=="impact":
        for r in z['affected']:yield "• "+str(r['level'])+" · "+safe(r['key'])+" · "+ROLES[r['role']]
    elif op=="show":
        r=z['node']
        yield safe(r["key"])+" · "+ROLES[r["role"]]+" · "+STATUS[z["status"]]+" · "+safe(r["owner"])+" · № "+str(r['rev'])
        for field,label in (("place","Где"),("file","Файл"),("text","Запись"),("criterion","Как проверить"),("scope","Область"),("exception","Исключение"),("reason","Основание"),("note","Замечание"),("sha","SHA-256")):
            if r.get(field):yield label+" · "+safe(r[field],1600)
        if z.get('last_check'):yield "Последнее наблюдение · "+status_text(z['last_check'])
        if r.get('test'):yield "Проверка · "+r['test']['mode']+" · "+safe(r['test']['target'])
        yield from anchor_lines(r)
        for v in z['dependencies']:yield "• "+safe(v['key'])+" · № "+str(v['rev'])+" · "+STATUS[v['status']]
        for line in z['changes']:yield "• "+safe(line)
    elif op=="compare":
        yield "Содержимое "+("совпало." if z["equal"] else "различается.")+" Назначение "+("совпадает." if z["same_purpose"] else "различается.")
        for r in [z['left'],z['right']]:yield "• № "+str(r['receipt'])+" · "+safe(r['key'])+" · "+r["sha"]
    elif op=="history":
        yield "Событий · "+str(z["total"])
        for e in z["records"]:
            r=e["body"]
            yield "• № "+str(e["seq"])+" · "+e["at"][:19]+" UTC · "+safe(e['actor'])+" · "+ACTIONS[e["kind"]]+" · "+safe(r.get("key",""))
            if r.get("observation"):yield status_text(r)
            else:
                value=next((r[k] for k in ("reason","text","goal","note","file") if r.get(k)),"")
                if value:yield safe(value,280)
            if r.get('place'):yield "Место · "+safe(r['place'])
    elif op in ("lessons","examples"):
        yield "Найдено · "+str(z["total"])+". Используй только указанные свойства. Запись об опыте не заменяет проверку текущей работы."
        for r in z["records"]:
            yield "• "+safe(r["key"])+" · № "+str(r['rev'])+" · "+safe(r.get("text") or r.get("file"),520)
            yield "Применимо · "+safe(r["scope"])+". Исключение · "+safe(r["exception"])
            if r.get('frozen'):yield "Выпуск № "+str(r["from_release"])+" · архивный снимок поступления № "+str(r["receipt"])+" · "+r["sha"]
            if 'observed' in r:yield ("Успешное наблюдение" if r['observed'] else "Сохранён отказ")+" · проверка № "+str(r['check'])+" · "+("последнее состояние" if r["current"] else "история")
            if r.get('failure'):yield "При отказе · "+safe(r['failure'])
            if r.get('attempts',0)>1:yield "Повторных проверок с отказом в этом эпизоде · "+str(r["attempts"]-1)+". Все попытки есть в истории."
            if r.get('changed_basis'):yield "Основание или критерий изменился. Успех другой версии не доказывает исправление этого отказа."
            if r.get('reobserved_at'):yield "Наблюдение № "+str(r["reobserved_at"])+" успешно при тех же байтах результата. Изменение файла не подтверждено."
            if r.get('passed_at'):
                if r.get("change"):yield "Правка · "+safe(r["change"])
                yield "Проверка № "+str(r["passed_at"])+" прошла · "+safe(r['success'])
            if r.get("expert"):yield "Профиль · "+safe(r["expert"])
            yield from anchor_lines(r)
            if not r.get("available",True):yield "Сверь архивную копию. Исходник изменился или недоступен."
    elif op=="recheck":yield status_text(z)
    elif op in ("backup","audit","restore"):
        if z.get("events"):yield "Событий · "+str(z["events"])+" · уникальных вложений · "+str(z["objects"])
        yield "Проверено байтов · "+str(z["bytes"])
        if z.get("output"):yield "Файл · "+safe(z["output"])+" · SHA-256 "+z["sha256"]
    if z.get("next_offset") is not None:yield "Далее · "+op+" с offset="+str(z["next_offset"])

def main():
    cli=argparse.ArgumentParser(description="Локальные дела .my_antislop. По умолчанию один текстовый отчёт. Входные параметры — из стандартного ввода UTF-8.")
    cli.add_argument('archive',type=Path)
    cli.add_argument('op',choices=ALL+("batch",))
    cli.add_argument('--key')
    cli.add_argument('--offset',type=int)
    cli.add_argument('--limit',type=int)
    cli.add_argument('--receipt',type=int)
    cli.add_argument('--destination')
    cli.add_argument('--stdin',action="store_true",help="прочитать дополнительные поля операции со стандартного ввода")
    cli.add_argument('--raw',action='store_true',help="машиночитаемый результат для внешнего кода")
    args=cli.parse_args()
    a={k:v for k,v in vars(args).items() if v is not None and k not in ("stdin","raw")}
    a["archive"]=str(args.archive.absolute())
    if args.stdin:
        raw=sys.stdin.buffer.read(524289)
        need(len(raw)<=524288,"Аргументы слишком велики.")
        more=json.loads(raw,object_pairs_hook=verify_result.unique,parse_constant=verify_result.invalid_number)
        need(type(more) is dict and not a.keys()&more.keys(),"Не повторяй реквизиты команды во входных данных.")
        a.update(more)
    if args.op=="backup" and a.get("destination"):a["destination"]=str(Path(a["destination"]).absolute())
    result=execute(a)
    print(encode(result) if args.raw else headline(result)+"\n\n"+"\n".join(to_lines(result)))
    if args.op=="batch" and result["failed"]:return 1
    if args.op in ("check","recheck","preflight"):
        ok=result['event']['body']['passed'] if args.op=="check" else result['passed'] if args.op=="recheck" else result['ready']
        if not ok:return 1
    return 0

if __name__=="__main__":
    for f in (sys.stdout,sys.stderr):
        if hasattr(f,'reconfigure'):f.reconfigure(encoding='utf-8')
    try:raise SystemExit(main())
    except (KeyError,TypeError,ValueError,OSError,sqlite3.Error,ArithmeticError,csv.Error,RecursionError) as exc:
        print("Дело не обработано. "+safe(str(exc),260),file=sys.stderr)
        raise SystemExit(2)
