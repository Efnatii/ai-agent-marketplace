"""Two named backends. The generic OCR and MILP examples have separate receipts."""
import hashlib,json,sys
from pathlib import Path
from guest_live143 import script
from local_host import pack
from roundtrip import result

def exercise(turn,interpreter,models):
    assert interpreter.resolve(strict=True)==interpreter
    assert models.resolve(strict=True)==models and (models/'eng.traineddata').is_file()
    prefix="""import json,sys
from pathlib import Path
sys.dont_write_bytecode=True
import importlib.metadata as metadata
def report(v):
    print(json.dumps(v,ensure_ascii=False))
"""
    ocr=prefix+"""
import tesserocr as api
import numpy as np,cv2
assert Path(api.__file__).is_relative_to(sys.prefix)
img=np.full((120,460),255,np.uint8)
cv2.putText(img,"47053",(50,88),cv2.FONT_HERSHEY_SIMPLEX,3,0,5,cv2.LINE_AA)
with api.PyTessBaseAPI(path=sys.argv[1],lang="eng",psm=api.PSM.SINGLE_LINE)as engine:
    engine.SetVariable("tessedit_char_whitelist","0123456789")
    engine.SetImageBytes(img.tobytes(),460,120,1,460)
    value=engine.GetUTF8Text().strip()
report([api.tesseract_version().splitlines()[0],metadata.version("tesserocr"),value])
"""
    solve=prefix+"""
from ortools.sat.python import cp_model
import google.protobuf
assert Path(cp_model.__file__).is_relative_to(sys.prefix)
assert Path(google.protobuf.__file__).is_relative_to(sys.prefix)
m=cp_model.CpModel()
x=m.new_int_var(0,10,"x")
y=m.new_int_var(0,10,"y")
m.add(2*x+y>=4)
m.minimize(5*x+2*y)
s=cp_model.CpSolver()
s.parameters.num_search_workers=1
status=s.solve(m)
assert status==cp_model.OPTIMAL
report([google.protobuf.__version__,metadata.version("ortools"),[int(s.objective_value),[s.value(x),s.value(y)]]])
"""
    rows=[]
    cases=[(202,"Прочитать контрольную строку через Tesseract",ocr,[str(models)],"47053"),
           (215,"Определить точную целочисленную стоимость через CP-SAT",solve,[],
            min([5*a+2*b,[a,b]]for a in range(11)for b in range(11)if 2*a+b>=4))]
    specs=[dict(language="python",interpreter=str(interpreter),mode="isolated",title=t,code=code,
                **({"args":args}if args else {}))for _,t,code,args,_ in cases]
    src='// @exec: {"yield_time_ms":60000}\nconst specs='+pack(specs)+';\n'+script.split('\n',1)[1]
    reply,calls,ms=turn("Сверить OCR и дискретный расчёт через выбранные библиотеки",src)
    sent=[c['arguments']for c in calls if c['arguments'].get('code')]
    assert len(sent)==2 and sorted(s['code'] for s in sent)==sorted(s['code']for s in specs)
    assert all(v['interpreter']==str(interpreter)and v['mode']=='isolated' for v in sent)
    for (n,title,code,_,expected),v in zip(cases,result(reply),strict=True):
        assert not v.get("failed")and v.get("exit")in(0,None),str(v)[-510:]
        backend,version,value=json.loads(v['out'])
        assert value==expected,(n,value,expected)
        rows.append(dict(id=n,title=title,backend=backend,version=version,observed=value,want=expected,
                         source=hashlib.sha256(code.encode()).hexdigest(),waits=v['waits']))
    assert len(calls)==2+sum(v['waits']for v in rows)
    return dict(samples=rows,ms=round(ms,1),calls=len(calls))
