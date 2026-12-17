#!/usr/bin/env python3
"""Bind a declared scope to approved inputs, then read the actual deliverables.
No shell, network, automatic installation or changes to source or deliverable files.
The tool checks measurements and record integrity. It cannot confer user approval.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from decimal import Decimal, localcontext
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

sys.dont_write_bytecode = True
if __name__ == "__main__" and str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_delivery import checked_name, zip_index, compare, read_manifest, sha256
from check_edit import expected_bytes, ENCODINGS
from review import registry, select

SHA = re.compile(r"[0-9a-f]{64}")
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,90}")
VALUE = re.compile(r"[+\-−]?(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,]\d+)?")
FORMATS = {"txt","docx","pdf","xlsx"}
KINDS = {
    "copy": ({"source"}, set()),
    "edit": ({"source","replacements"}, {"encoding"}),
    "text": (set(), {"include","exclude","counts","format","page"}),
    "table": ({"source","columns"}, {"delimiter","ordered","key","exact_columns"}),
    "edges": ({"source","directed"}, set()),
    "zip": ({"source"}, {"exact"}),
    "pages": ({"number"},set()),
    "amount": ({"expected","unit","reads"}, set()),
    "cell": ({"sheet","cell","expected"}, {"mode"}),
    "observed": ({"expected","method"},set()),
}


class UnavailableDecision(ValueError):
    """A valid decision history no longer supplies the previously selected input."""
    def __init__(self,reason,*,inactive=None,log=None):
        super().__init__(reason)
        self.log=log
        self.inactive=inactive or {}
        self.boundary=("Отзыв, отказ и запись другого владельца не заменяют действующее принятие. "
                       "Изменение журнала или фиксации не создаёт согласования.") if self.inactive else (
                       "Сначала сверь действующий исходник по решению владельца. Не переноси приёмку со старой версии.")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for name,value in pairs:
        require(name not in result,"Duplicate JSON field: "+name)
        result[name]=value
    return result


def invalid_number(value):
    raise ValueError("Non-finite value: "+value)


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique,parse_constant=invalid_number)


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")


def fingerprint(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def digest(path):
    with path.open("rb") as f:
        return sha256(f)


def string(value):
    return isinstance(value,str) and bool(value.strip())


def words(value):
    return isinstance(value,list) and bool(value) and all(string(v) for v in value) and len(set(value))==len(value)


def integer(value,minimum=1):
    return type(value) is int and value>=minimum


def schema(value,must,optional=()):
    require(isinstance(value,dict),"Expected a JSON object")
    actual=set(value)
    extra=actual-set(must)-set(optional)
    missing=set(must)-actual
    require(not extra and not missing,f"Extra fields {sorted(extra)}, missing fields {sorted(missing)}")


def file_at(root,name,existing=True):
    require(string(name),"Expected a nonempty relative path")
    checked_name(name)
    p=root/name
    # A named file may be missing at pin time. Any extant parent must be real.
    for part in (p,*p.parents):
        if part==root:break
        require(not part.is_symlink() and not getattr(part,"is_junction",lambda:False)(),"Linked path: "+name)
    require(p.resolve().is_relative_to(root),"Outside case: "+name)
    if existing:require(p.is_file(),"File not found: "+name)
    return p


def number(s):
    require(isinstance(s,str) and VALUE.fullmatch(s) is not None,"Use a finite decimal string: "+repr(s))
    return Decimal(re.sub(r"[ \u00a0\u202f]","",s).replace(",",".").replace("−","-"))


def sheet_addr(r):
    require(string(r["sheet"]) and isinstance(r["cell"],str),"Expected sheet and cell address")
    hit=re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]{0,6})",r["cell"])
    require(hit and int(hit[2])<=1048576 and (len(hit[1])<3 or hit[1]<="XFD"),"Address outside the XLSX grid")


def consistent(index,key,value,origin,subject):
    expected,first=index.setdefault(key,(value,origin))
    require(expected==value,f"Incompatible {subject} for {key}: {first} vs {origin}")


def validate_interactions(checks):
    """Reject jointly impossible, measurable conditions. Do not infer semantic approval."""
    pages={};requested_pages=[];text={};locations={};cells={};modes={}
    def cell_value(r,mode,value,origin):
        key=(r["target"],r["sheet"],r["cell"])
        if mode!="stored":
            consistent(modes,key,mode!="literal",origin,"cell kinds")
        if mode!="formula":
            value=("numeric",Decimal(str(value))) if type(value) in (int,float,Decimal) else (type(value).__name__,value)
        consistent(cells,(key,mode=="formula"),value,origin,"cell values")
    def note(r,field,label,n):
        key=(r["target"],r.get("format","txt"),r.get("page"))
        entry=text.setdefault(key,{"need":{},"ban":{},"count":{}})
        if n is not None:
            consistent(entry["count"],label,n,r["id"],"literal counts")
        entry[field][label]=r["id"]
    for x in checks:
        kind=x["kind"];origin=x["id"]
        if kind=="pages":consistent(pages,x["target"],x["number"],origin,"page counts")
        if "page" in x:requested_pages.append((x["target"],x["page"],origin))
        if kind=="text":
            for k in x.get("include",[]):note(x,"need",k,None)
            for k in x.get("exclude",[]):note(x,"ban",k,None)
            for k,n in x.get("counts",{}).items():note(x,"need" if n else "ban",k,n)
        if kind=="cell":cell_value(x,x.get("mode","literal"),x["expected"],origin)
        if kind=="amount":
            value=number(x["expected"])
            for r in x["reads"]:
                if "page" in r:requested_pages.append((r["target"],r["page"],origin))
                if r["format"]=="xlsx":cell_value(r,"stored",value,origin)
                key=tuple(sorted((k,v) for k,v in r.items() if k!="unit_after"))
                consistent(locations,key,(value,x["unit"]),origin,"amount values or unit labels")
    for target,page,origin in requested_pages:
        if target in pages:
            maximum,first=pages[target]
            require(page<=maximum,f"Page {page} exceeds {maximum} in {target}: {first} vs {origin}")
    minimum={}
    for (target,fmt,page),entry in text.items():
        whole=text.get((target,fmt,None),{})
        bans={**whole.get("ban",{}),**entry["ban"]}
        for phrase,origin in entry["need"].items():
            for forbidden,other in bans.items():
                require(forbidden not in phrase,f"Conflicting text on {target}: {other} vs {origin}")
            for label,(n,other) in entry["count"].items():
                require(phrase.count(label)<=n,f"Required text exceeds count on {target}: {other} vs {origin}")
            if page is not None:
                for label,(n,other) in whole.get("count",{}).items():
                    # Whole-document extraction joins pages with a newline.
                    if "\n" in label or "\r" in label:continue
                    count=max(phrase.count(label),entry["count"].get(label,(0,None))[0])
                    per_page=minimum.setdefault((target,fmt,label),{})
                    per_page[page]=max(count,per_page.get(page,0))
                    require(sum(per_page.values())<=n,f"Page counts exceed total on {target}: {other} vs {origin}")


def validate_contract(c,reg):
    schema(c,{"task","sources","targets","checks"},{"profiles","requirements"})
    require(string(c["task"]),"Missing task")
    if "profiles" in c:
        require(words(c["profiles"]) and set(c["profiles"])<=reg["profiles"].keys(),"Bad profiles")
    for key in ["sources","targets"]:
        d=c[key]
        require(isinstance(d,dict) and d and all(IDENT.fullmatch(k) for k in d),"Bad "+key)
    names=set()
    for s in c["sources"].values():
        schema(s,{"path","role","authority"},{"sha256"})
        require(all(string(s[x]) for x in ("path","role","authority")),"Missing source role or authority")
        if "sha256" in s:require(SHA.fullmatch(s["sha256"]) is not None,"Invalid approved digest")
        checked_name(s["path"])
        names.add(s["path"].casefold())
    for p in c["targets"].values():
        require(string(p) and p.casefold() not in names,"Output overlaps an input or another output")
        checked_name(p)
        names.add(p.casefold())
    require(isinstance(c["checks"],list) and c["checks"],"Empty checks")
    ids=set();covered=set();active=set()
    for x in c["checks"]:
        require(isinstance(x,dict) and x.get("kind") in KINDS,"Unknown check kind")
        typ=x["kind"]
        required,optional=KINDS[typ]
        common={"id","rule","kind","criterion"}|({"target"} if typ!="amount" else set())
        schema(x,required|common,optional)
        require(isinstance(x["id"],str) and IDENT.fullmatch(x["id"]) and x["id"] not in ids,"Bad or duplicated check ID")
        ids.add(x["id"])
        require(x["rule"] in reg["rules"] and string(x["criterion"]),"Missing rule or criterion")
        active.add(reg["rules"][x["rule"]]["profile"])
        if "source" in x: require(x["source"] in c["sources"],"Unknown input")
        if "target" in x:
            require(x["target"] in c["targets"],"Unknown target")
            covered.add(x["target"])
        if "format" in x:require(x["format"] in {"txt","docx","pdf"},"Unsupported text format")
        if "page" in x:require(x.get("format")=="pdf" and integer(x["page"]),"Page needs PDF and a positive number")
        if typ=="edit":
            require("encoding" not in x or x["encoding"] in ENCODINGS,"Unknown encoding")
            require(isinstance(x["replacements"],list) and x["replacements"],"Missing replacements")
        if typ=="text":
            require(set(x)&{"include","exclude","counts"},"Empty text check")
            for key in ("include","exclude"):
                if key in x:require(words(x[key]),"Text criteria must be unique nonempty strings")
            if "counts" in x:
                n=x["counts"]
                require(isinstance(n,dict) and n and all(string(k) and integer(v,0) for k,v in n.items()),"Bad counts")
            require(not set(x.get("include",[]))&set(x.get("exclude",[])),"Contradictory text checks")
            for label,n in x.get("counts",{}).items():
                require(label not in x.get("exclude",[]) or n==0,"Excluded text requested in count")
                require(label not in x.get("include",[]) or n>0,"Included text forbidden in count")
            wanted=list(x.get("include",[]))+[k for k,n in x.get("counts",{}).items() if n]
            banned=list(x.get("exclude",[]))+[k for k,n in x.get("counts",{}).items() if not n]
            require(not any(b in a for a in wanted for b in banned),"Required text contains forbidden text")
        if typ=="table":
            require(words(x["columns"]) and x.get("delimiter",",") in [",",";","\t","|"],"Bad columns or delimiter")
            if "key" in x:require(words(x["key"]) and set(x["key"])<=set(x["columns"]),"Key columns must be checked")
        for key in ("ordered","exact_columns","directed","exact"):
            if key in x:require(type(x[key]) is bool,"Expected boolean "+key)
        if typ=="pages":require(integer(x["number"]),"Invalid page count")
        if typ=="amount":
            number(x["expected"])
            require(string(x["unit"]) and isinstance(x["reads"],list) and x["reads"],"Set a unit and the reading locations")
            locations=set()
            for r in x["reads"]:
                schema(r,{"target","format"},{"after","sheet","cell","page","unit_after"})
                require(r["format"] in FORMATS and r["target"] in c["targets"],"Invalid amount location")
                covered.add(r["target"])
                if r["format"]=="xlsx":
                    schema(r,{"target","format","sheet","cell"})
                    sheet_addr(r)
                else:
                    schema(r,{"target","format","after"},{"page","unit_after"})
                    require(string(r["after"]),"Expected one literal amount anchor")
                    if "page" in r:require(r["format"]=="pdf" and integer(r["page"]),"Bad PDF page")
                    if "unit_after" in r:require(type(r["unit_after"]) is bool,"Invalid unit flag")
                loc=fingerprint({k:v for k,v in r.items() if k!="unit_after"})
                require(loc not in locations,"Duplicate amount location")
                locations.add(loc)
        if typ=="cell":
            sheet_addr(x)
            mode=x.get("mode","literal")
            require(mode in {"literal","formula","cache"},"Invalid cell mode")
            require(type(x["expected"]) in (str,int,float,bool,type(None)),"Expected a cell literal")
            if mode=="formula":require(string(x["expected"]) and x["expected"].startswith("="),"Expected a formula")
            if mode=="cache":require(x["expected"] is not None,"An empty cache cannot verify a value")
        if typ=="observed":
            require(string(x["expected"]) and x["method"] in {"render","native","workflow","reader","semantic","independent"},"Specify an expected observation and method")
    require(covered==set(c["targets"]),"Uncovered targets: "+str(sorted(set(c["targets"])-covered)))
    require(set(c.get("profiles",[]))<=active,"A declared profile has no criterion")
    if "requirements" in c:
        req=c["requirements"]
        require(isinstance(req,dict) and req,"Supply a nonempty map of requested outcomes")
        for key,item in req.items():
            schema(item,{"where","expected","checks"})
            require(IDENT.fullmatch(key) and string(item["where"]) and string(item["expected"]),"Specify the requirement and its origin")
            require(words(item["checks"]) and set(item["checks"])<=ids,"Requirement has missing or invalid checks: "+key)
    validate_interactions(c["checks"])
    return ids


def resolve_inputs(path):
    """Bind only the approved objects in scope. Superseding decisions invalidate their old pin."""
    c=read(path)
    require(isinstance(c,dict) and isinstance(c.get("sources"),dict),"Supply contract sources")
    if "decision_log" not in c:return c,{}
    from select_sources import resolve,field
    root=path.resolve().parent
    name=c.pop("decision_log")
    log=file_at(root,name)
    require(not path.samefile(log),"The decision log cannot be the contract")
    relevant={}
    for key,s in c["sources"].items():
        if isinstance(s,dict) and "decision" in s:
            schema(s,{"decision"})
            require(string(s["decision"]) and IDENT.fullmatch(s["decision"]),"Bad decision reference")
            relevant[key]=s["decision"]
    require(relevant,"Decision log supplied without a bound source")
    outcome=resolve(read(log),log.parent)
    missing={key:obj for key,obj in relevant.items() if obj not in outcome["bindings"]}
    if missing:
        reasons=["Журнал решений "+field(name)+" · "+outcome["unresolved"].get(obj,"Объект отсутствует в журнале.")+" Объект "+key+"." for key,obj in missing.items()]
        inactive={key:outcome["inactive"][obj] for key,obj in missing.items() if obj in outcome["inactive"]}
        raise UnavailableDecision(" / ".join(reasons),inactive=inactive,log=name)
    bindings={}
    for key,object_id in relevant.items():
        record=dict(outcome["bindings"][object_id])
        selected=file_at(log.parent,record["path"])
        record["path"]=selected.relative_to(root).as_posix()
        bindings[key]=record
        c["sources"][key]={k:record[k] for k in ("path","role","authority","sha256")}
    for f in [*(x["path"] for x in c["sources"].values()),*c.get("targets",{}).values()]:
        item=file_at(root,f,False)
        require(not item.exists() or not item.samefile(log),"Decision log aliases input or output")
    return c,dict(log=name,selected=bindings)


def check_decisions(previous,current):
    if previous==current:return
    prev=previous.get("selected",{})
    following=current.get("selected",{})
    changes=[]
    for k in sorted(set(prev)|set(following)):
        if prev.get(k)==following.get(k):continue
        old=prev.get(k,{});new=following.get(k,{})
        changes.append(k+" · "+str(old.get("path","—"))+" → "+str(new.get("path","—"))+
                       " · "+str(new.get("authority","нет нового решения")))
    from select_sources import field
    label="Журнал решений "+field(current["log"])+" · " if current.get("log") else ""
    raise UnavailableDecision(label+"Изменилось решение о рабочем исходнике. "+" / ".join(changes),log=current.get("log"))


def make_pin(contract_path,reg,previous=None):
    root=contract_path.resolve().parent
    contract_hash=digest(contract_path)
    c,decisions=resolve_inputs(contract_path)
    if previous is not None:check_decisions(previous.get("decisions",{}),decisions)
    validate_contract(c,reg)
    inputs={}
    for key,s in c["sources"].items():
        p=file_at(root,s["path"])
        require(not p.samefile(contract_path),"Keep the contract separate from source evidence")
        inputs[key]=digest(p)
        require(inputs[key]==s.get("sha256",inputs[key]),"Approved source changed: "+key)
    seen=[contract_path]+[root/r["path"] for r in c["sources"].values()]
    for p in c["targets"].values():
        target=file_at(root,p,existing=False)
        if target.exists():
            require(target.is_file() and not any(target.samefile(q) for q in seen),"Output aliases another item or is not a file")
            seen.append(target)
    content={}
    for x in c["checks"]:
        if x["kind"] in ("copy","edit"):
            value=inputs[x["source"]]
            if x["kind"]=="edit":
                expected=expected_bytes(file_at(root,c["sources"][x["source"]]["path"]).read_bytes(),x,x.get("encoding"))
                value=hashlib.sha256(expected).hexdigest()
            consistent(content,x["target"],value,x["id"],"required file contents")
    require(contract_hash==digest(contract_path),"Contract changed during selection")
    scope=dict(schema=1,contract=contract_path.name,contract_sha256=contract_hash,sources=inputs,
               registry_sha256=fingerprint(reg),version=reg["version"])
    if decisions:scope["decisions"]=decisions
    return {**scope,"pin":fingerprint(scope)}


def pdf_value(p,page=None,count=False):
    with p.open("rb") as stream:
        require(b"%PDF-" in stream.read(1024),"Expected actual PDF bytes")
    try:
        import pymupdf
    except ImportError:
        from pypdf import PdfReader
        with p.open("rb") as stream:
            doc=PdfReader(stream,strict=True)
            require(not doc.is_encrypted,"Expected readable PDF")
            if count:return len(doc.pages)
            if page is not None:require(1<=page<=len(doc.pages),"Missing PDF page")
            values=[doc.pages[i].extract_text() for i in ([page-1] if page is not None else range(len(doc.pages)))]
    else:
        with pymupdf.open(p) as doc:
            require(doc.is_pdf and not doc.needs_pass,"Expected readable PDF")
            if count:return len(doc)
            if page is not None:require(1<=page<=len(doc),"Missing PDF page")
            values=[doc[i].get_text() for i in ([page-1] if page is not None else range(len(doc)))]
    require(values and all(t and t.strip() for t in values),"Page without a readable text layer")
    return "\n".join(values)


def extract_text(p,fmt,page=None):
    if fmt=="txt":
        require(p.suffix.casefold() not in {".pdf",".docx",".xlsx",".zip"},"Specify actual format")
        text=p.read_text("utf-8-sig")
        require(text.strip() and "\x00" not in text,"No readable UTF-8 text")
        return text
    if fmt=="pdf":
        return pdf_value(p,page)
    if fmt=="docx":
        import docx
        document=docx.Document(str(p))
        values=[x.text for x in document.paragraphs]
        values.extend(cell.text for t in document.tables for row in t.rows for cell in row.cells)
        text="\n".join(values)
        require(text.strip(),"No readable paragraphs or tables")
        return text
    raise ValueError("Unsupported text format")


def get_cell(path,r,mode):
    import openpyxl
    if mode=="cache":
        get_cell(path,r,"formula")
    book=openpyxl.load_workbook(path,data_only=(mode in {"cache","stored"}),read_only=True,keep_links=False)
    try:
        require(r["sheet"] in book.sheetnames,"Sheet not found")
        cell=book[r["sheet"]][r["cell"]]
        require(cell.data_type!="e","Cell error: "+str(cell.value))
        if mode=="formula":require(cell.data_type=="f","Expected formula at "+r["cell"])
        if mode=="literal":require(cell.data_type!="f","Formula found where a literal is required")
        if mode in {"cache","stored"}:require(cell.value is not None,"Empty cell or unavailable calculation cache")
        return cell.value
    finally:
        book.close()


def read_amount(path,r,unit):
    if r["format"]=="xlsx":
        v=get_cell(path,r,"stored")
        require(type(v) in (float,int),"Amount cell must be numeric")
        return Decimal(str(v))
    s=extract_text(path,r["format"],r.get("page"))
    anchor=r["after"]
    require(s.count(anchor)==1,"Amount anchor missing or ambiguous: "+anchor)
    tail=s.split(anchor,1)[1].lstrip()
    hit=VALUE.match(tail)
    require(hit is not None,"No amount at declared position")
    rest=tail[hit.end():]
    require(not re.match(r"[.,]\d|[ \u00a0\u202f]*\d|[eE][0-9+-]",rest),"Ambiguous numeric token")
    if not r.get("unit_after",True):
        require(not rest.strip() or rest.startswith(("\n","\r","\t")) or rest.strip() in (".",",",";"),"Unit elsewhere requires an isolated value")
    if r.get("unit_after",True):
        token=rest.lstrip()
        require(token.startswith(unit) and not re.match(r"[\w/%²³⁻×·^]",token[len(unit):]),"Expected amount unit "+unit)
    return number(hit[0])


def table(path,r):
    with path.open(encoding="utf-8-sig",newline="") as f:
        src=csv.reader(f,delimiter=r.get("delimiter",","),strict=True)
        columns=next(src,[])
        req=r["columns"]
        require(words(columns) and set(req)<=set(columns),"Missing, duplicated or blank column")
        if r.get("exact_columns",True):require(columns==req,"Unexpected columns or order")
        rows=[];keys=set()
        for n,row in enumerate(src,2):
            require(len(row)==len(columns),f"Bad row width at {n}")
            d=dict(zip(columns,row))
            if "key" in r:
                k=tuple(d[p] for p in r["key"])
                require(all(string(v) for v in k) and k not in keys,f"Ambiguous key at {n}")
                keys.add(k)
            rows.append(tuple(d[p] for p in req))
    require(rows,"No table rows")
    return rows


def edges(path,directed):
    source=read(path)
    require(isinstance(source,list) and source,"Expected a nonempty JSON array of port pairs")
    pairs=[]
    for pair in source:
        require(isinstance(pair,list) and len(pair)==2 and all(string(v) for v in pair),"Expected two port IDs")
        pairs.append(tuple(pair if directed else sorted(pair)))
    return pairs


def compare_rows(expected,actual,ordered):
    left=Counter(expected);right=Counter(actual)
    missing=list((left-right).elements());extra=list((right-left).elements())
    order=not ordered or expected==actual
    return dict(ok=left==right and order,expected_count=len(expected),actual_count=len(actual),
                missing=missing,extra=extra,order_checked=ordered,order_equal=order if ordered else None)


def measure(c,root,inputs,targets,obs,pin):
    kind=c["kind"]
    p=targets.get(c.get("target"))
    src=inputs.get(c.get("source"))
    if kind=="copy":
        return dict(ok=digest(src)==digest(p),expected=digest(src),actual=digest(p))
    if kind=="edit":
        expect=expected_bytes(src.read_bytes(),c,c.get("encoding"))
        return dict(ok=p.read_bytes()==expect,expected=hashlib.sha256(expect).hexdigest(),actual=digest(p))
    if kind=="text":
        t=extract_text(p,c.get("format","txt"),c.get("page"))
        missing=[v for v in c.get("include",[]) if v not in t]
        forbidden=[v for v in c.get("exclude",[]) if v in t]
        mismatch={v:dict(expected=n,actual=t.count(v)) for v,n in c.get("counts",{}).items() if t.count(v)!=n}
        return dict(ok=not(missing or forbidden or mismatch),missing=missing,forbidden=forbidden,counts=mismatch,
                    scope="literal text only; DOCX main paragraphs and top-level tables, PDF text layer")
    if kind=="table":
        return compare_rows(table(src,c),table(p,c),c.get("ordered",True))
    if kind=="edges":
        return compare_rows(edges(src,c["directed"]),edges(p,c["directed"]),False)
    if kind=="zip":
        inventory=read_manifest(src)
        with ZipFile(p) as z:
            items=zip_index(z)
            crc=z.testzip()
            require(crc is None,"Bad ZIP entry: "+str(crc))
            return compare(inventory,items,z.open,c.get("exact",True))
    if kind=="pages":
        actual=pdf_value(p,count=True)
        return dict(ok=actual==c["number"],expected=c["number"],actual=actual,scope="page count only")
    if kind=="amount":
        requested=number(c["expected"])
        readings=[];values=[];unavailable=False;errors=False
        for r in c["reads"]:
            try:
                value=read_amount(targets[r["target"]],r,c["unit"])
                values.append(value)
                readings.append(dict(location=r,value=str(value)))
            except ImportError as e:
                readings.append(dict(location=r,pending=True,error="Optional reader unavailable: "+str(e)))
                unavailable=True
            except Exception as e:
                readings.append(dict(location=r,error=type(e).__name__+": "+str(e)))
                errors=True
        with localcontext() as ctx:
            ctx.prec=max(50,2*max([len(str(v)) for v in values]+[len(str(requested))])+20)
            for result in readings:
                if "value" in result:result["delta"]=str(Decimal(result["value"])-requested)
            incorrect=errors or any(v!=requested for v in values)
            return dict(ok=not (unavailable or incorrect),pending=unavailable and not incorrect,expected=str(requested),unit=c["unit"],
                        readings=readings,
                        scope="decimal equality, no recalculation; XLSX unit supplied by contract")
    if kind=="cell":
        mode=c.get("mode","literal")
        v=get_cell(p,c,mode)
        expected=c["expected"]
        ok=v==expected and (type(v)==type(expected) or (type(v) in (int,float) and type(expected) in (int,float)))
        return dict(ok=ok,actual=v,expected=expected,mode=mode,scope="stored content; no recalculation")
    if kind=="observed":
        if c["id"] not in obs:return dict(ok=False,reason="observation required",pending=True)
        record=obs[c["id"]]
        schema(record,{"pin","method","target_sha256","file","file_sha256","where","action","actual"})
        require(record["pin"]==pin and record["method"]==c["method"],"Wrong contract or observation method")
        require(all(string(record[k]) for k in ("where","action","actual")),"Missing location, action or result")
        require(record["target_sha256"]==digest(p),"Observation belongs to different target bytes")
        proof=file_at(root,record["file"])
        require(proof.stat().st_size>0 and not any(proof.samefile(x) for x in [*inputs.values(),*targets.values()] if x.is_file()),"Supply a separate nonempty observation record")
        require(digest(proof)==record["file_sha256"],"Observation file changed")
        return dict(ok=record["actual"]==c["expected"],method=record["method"],actual=record["actual"],expected=c["expected"],evidence_sha256=record["file_sha256"],
                    where=record["where"],action=record["action"],evidence=record["file"],
                    scope="reported observation and file binding; truth of record not automatically assessed")
    raise ValueError("Unknown check")


def check(lock,observations=None):
    root=lock.resolve().parent
    require(not lock.is_symlink(),"Linked lock")
    lock_hash=digest(lock)
    pin=read(lock)
    schema(pin,{"schema","contract","contract_sha256","sources","registry_sha256","version","pin"},{"decisions"})
    path=file_at(root,pin["contract"])
    reg=registry()
    current=make_pin(path,reg,previous=pin)
    require(pin==current,"Inputs, contract or rules changed since pinning")
    c,decisions=resolve_inputs(path)
    require(decisions==pin.get("decisions",{}),"Source decision changed during verification")
    inputs={k:file_at(root,r["path"]) for k,r in c["sources"].items()}
    targets={k:file_at(root,n,False) for k,n in c["targets"].items()}
    observation_hash=digest(observations) if observations else None
    obs=read(observations) if observations else {}
    valid_ids={x["id"] for x in c["checks"] if x["kind"]=="observed"}
    require(isinstance(obs,dict) and set(obs)<=valid_ids,"Unknown observation ID")
    target_hashes={};missing=[]
    for k,p in targets.items():
        if not p.is_file():missing.append(k);continue
        require(not any(p.samefile(q) for q in [path,lock,*inputs.values()] if q),"Output aliases input, contract or pin")
        if observations:require(not p.samefile(observations),"Observation log aliases output")
        target_hashes[k]=digest(p)
    results=[]
    for x in c["checks"]:
        keys=[x["target"]] if "target" in x else [r["target"] for r in x["reads"]]
        result={k:x[k] for k in ("id","kind","rule","criterion")}
        result["targets"]={k:c["targets"][k] for k in dict.fromkeys(keys)}
        try:
            if x["kind"]!="amount":require(not set(keys)&set(missing),"Missing target: "+str(sorted(set(keys)&set(missing))))
            if x["kind"]=="observed" and x["id"] in obs:
                proof=file_at(root,obs[x["id"]]["file"])
                require(not any(proof.samefile(q) for q in (path,lock,observations)),"Proof must be distinct from check metadata")
            result.update(measure(x,root,inputs,targets,obs,pin["pin"]))
        except ImportError as e:
            result.update(ok=False,pending=True,reason="Optional reader unavailable: "+str(e))
        except Exception as e:
            result.update(ok=False,reason=type(e).__name__+": "+str(e))
        results.append(result)
    require(all(digest(targets[k])==h for k,h in target_hashes.items()),"Target changed while verifying")
    require(digest(lock)==lock_hash and pin==make_pin(path,registry(),previous=pin),"Input or lock changed while verifying")
    if observations:require(observation_hash==digest(observations),"Observations changed while verifying")
    for r in results:
        if r.get("evidence"):
            require(r["evidence_sha256"]==digest(file_at(root,r["evidence"])),"Proof changed while verifying")
    pending=[x["id"] for x in results if x.get("pending")]
    failed=[x["id"] for x in results if not x["ok"] and not x.get("pending")]
    used={reg["rules"][x["rule"]]["profile"] for x in c["checks"]}
    suggested=set(select(reg,c["task"]))-used
    outcomes={}
    for name,req in c.get("requirements",{}).items():
        relevant=set(req["checks"])
        bad=sorted(relevant.intersection(failed));waiting=sorted(relevant.intersection(pending))
        outcomes[name]={**req,"failed":bad,"pending":waiting,"state":"failed" if bad else "incomplete" if waiting else "listed_checks_passed",
                        "targets":sorted({p for r in results if r["id"] in relevant for p in r["targets"].values()})}
    return dict(state="failed" if failed else "incomplete" if pending else "declared_checks_passed",decisions=decisions,
                pin=pin["pin"],sources=pin["sources"],targets=target_hashes,checks=results,failed=failed,pending=pending,
                requirements=outcomes,observations_sha256=observation_hash,
                measurements=sum(x["ok"] and x["kind"]!="observed" for x in results),
                recorded_observations=sum(x["ok"] and x["kind"]=="observed" for x in results),
                unassessed_profile_suggestions=sorted(suggested),
                limit="Only the listed checks. The user decision, completeness of the criteria, actual application behaviour and reader understanding require separate evidence.")


def summary(r):
    heading={"failed":"Проверка выполнена. Обнаружены расхождения. Выдача по указанным условиям не готова.",
             "incomplete":"Не все условия проверены. Подтвердить готовность нельзя.",
             "declared_checks_passed":"Перечисленные проверки пройдены. Полноту условий сверь с заданием."}
    lines=[heading[r["state"]]]
    # A decision, a failed comparison and a missing observation have different
    # effects. Never infer any of them from the order of checks or a nonzero exit.
    def label(x):
        return x["rule"]+" ("+x["id"]+")"
    failed=set(r["failed"])
    pending=set(r["pending"])
    passed={x["id"] for x in r["checks"] if x["ok"]}
    all_ids={x["id"] for x in r["checks"]}
    require(len(all_ids)==len(r["checks"]) and failed|pending|passed==all_ids
            and not ((failed&pending)|(failed&passed)|(pending&passed)),
            "Inconsistent check outcomes")
    for title,keys in (("Не пройдено",failed),("Нет подтверждения",pending),("Пройдено",passed)):
        names=[label(x) for x in r["checks"] if x["id"] in keys]
        lines.append(title+" · "+str(len(names))+" · "+(", ".join(names) if names else "нет"))
    for name,source in r.get("decisions",{}).get("selected",{}).items():
        lines.append("Основание · "+name+" · "+source["path"]+" · "+source["authority"])
    for key,x in r["requirements"].items():
        if x["failed"] or x["pending"]:
            lines.append(key+" · "+x["where"]+" · "+x["expected"]+" · "+", ".join(x["failed"]+x["pending"]))
    for x in r["checks"]:
        if x["ok"]:continue
        lines.append(("Нужны данные" if x["id"] in pending else "Не пройдено")+" · "+label(x)+" · "+x["criterion"]+" · "+", ".join(x["targets"].values()))
        if x.get("reason"):lines.append(x["reason"])
        if x.get("readings"):
            lines.append("Ожидалось "+x["expected"]+" "+x["unit"])
            for m in x["readings"]:
                target=x["targets"][m["location"]["target"]]
                if "error" in m:lines.append(target+" · "+m["error"])
                else:
                    delta=m["delta"]
                    comparison="совпадает" if not Decimal(delta) else "отклонение "+delta+" "+x["unit"]
                    lines.append(target+" · "+m["value"]+" "+x["unit"]+" · "+comparison)
        else:
            for k in ["expected","actual","missing","extra","forbidden","counts","order_equal","pending"]:
                if k in x and x[k] not in ([],{},None):
                    v=json.dumps(x[k],ensure_ascii=False,default=str)
                    lines.append(k+" = "+(v if len(v)<250 else v[:250]+"…"))
    lines.append(f'Пройдены измерения {r["measurements"]}, записи наблюдений {r["recorded_observations"]}. Расхождения {len(r["failed"])}, без подтверждения {len(r["pending"])}.')
    # Suggestions remain available in the JSON. Do not mix unassessed topics
    # with the actual findings in a recipient's summary.
    if failed or pending:
        lines.append("Основания для остановки · "+", ".join(label(x) for x in r["checks"] if x["id"] in failed|pending)+".")
    return "\n".join(lines)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="mode",required=True)
    p=sub.add_parser("pin")
    p.add_argument("contract",type=Path)
    p.add_argument("lock",type=Path)
    q=sub.add_parser("check")
    q.add_argument("lock",type=Path)
    q.add_argument("--observations",type=Path)
    style=q.add_mutually_exclusive_group()
    style.add_argument("--brief",action="store_true",help="retain all outcomes and failed readings, omit successful details")
    style.add_argument("--summary",action="store_true",help="human-readable results and deltas")
    opts=ap.parse_args()
    if opts.mode=="pin":
        require(opts.contract.resolve().parent==opts.lock.resolve().parent,"Keep lock next to contract")
        result=make_pin(opts.contract,registry())
        require(opts.lock.name.casefold() not in {Path(s).name.casefold() for s in read(opts.contract)["targets"].values()},"Lock aliases a target")
        with opts.lock.open("xb") as f:f.write(canonical(result)+b"\n")
    else:
        result=check(opts.lock,opts.observations)
        if opts.summary:
            print(summary(result))
            return 0 if result["state"]=="declared_checks_passed" else 1
        if opts.brief:
            result={k:v for k,v in result.items() if k not in ("sources","targets","observations_sha256")}
            result["checks"]=[r for r in result["checks"] if not r["ok"]]
    print(json.dumps(result,ensure_ascii=False,indent=2,default=str))
    return 0 if opts.mode=="pin" or result["state"]=="declared_checks_passed" else 1


if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr,"reconfigure"):sys.stderr.reconfigure(encoding="utf-8")
    try:
        raise SystemExit(main())
    except UnavailableDecision as e:
        if "--summary" in sys.argv[1:]:
            print("Передавать комплект нельзя. "+str(e))
            print(e.boundary)
        else:
            print(json.dumps({"state":"incomplete","reason":"source_decision","error":str(e),
                              "may_deliver":False,"decision_log":e.log,"inactive":e.inactive,"boundary":e.boundary},ensure_ascii=False))
        raise SystemExit(1)
    except Exception as e:
        if "--summary" in sys.argv[1:]:
            print("Проверка остановлена. Готовность к выдаче не подтверждена. "+str(e))
        else:
            print(json.dumps({"state":"invalid","error":type(e).__name__+": "+str(e)},ensure_ascii=False),file=sys.stderr)
        raise SystemExit(2)
