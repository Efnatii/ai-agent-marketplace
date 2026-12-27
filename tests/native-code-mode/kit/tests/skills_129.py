"""Verify the exact 24 inputs, selections and execution counts without any network requests."""
import sys,json,hashlib
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from skills_128 import links,read,sha,check
from selection129 import cases,request,pack,digest
from live_choice129 import tasks
def validate(root):
    plugin=root/'plugins/native-code-mode'
    names=links(plugin)
    native=root/'evidence/interface-129.json'
    schema=read(native)
    check(schema['parameters']['required']==['title']and schema['name']=='mcp__native_js__js','Title declaration')
    lang=schema['parameters']['properties']['language']['enum']
    check({'node','javascript','js','bun','python','powershell','sql'}<=set(lang),'Language selection')
    rule=plugin/'skills/native-execution/SKILL.md'
    system=rule.read_text('utf8').split('---',2)[-1].strip()
    check(len(system)<4950 and 'language:"powershell"'in system and 'title'in system,'Instruction in context')
    for replay,inputs,name,test in [
       (False,cases(),'routes-model-129.json','selection129.py'),
       (True,tasks(),'blind-129.json','live_choice129.py')]:
        log=read(root/'evidence'/name)
        inv=sha(root/'inventory.json')
        items=log['rows']
        check(len(items)==len(inputs)==12 and log['inventory']==inv,'Case count')
        for i,((tag,prompt,want),r) in enumerate(zip(inputs,items)):
            payload=request(system,schema,i,prompt)
            check(r['schema']==sha(native)and r['test']==sha(root/'tests'/test)and r['inventory']==inv,tag)
            check(r['tag']==tag and r['skill']==sha(rule) and r['request']==digest(pack(payload).encode()),tag)
            check(r['wire']==payload['model']=='openrouter/free' and r['speed']=='standard'and payload['service_tier']=='default'
                 and r['client']=='openrouter/openrouter-free' and r['synthetic']and r['http']==200 and r['backend'] and
                 r['usage']['cost']==0 and r['ms']>0 and r['usage']['total_tokens']>0,tag)
            if r['route']:check(r['language']==want['language'] and r['native']and not r['wrapper'],tag)
            if r['exact']:check(r['route']and r['title'],tag)
            if replay:
                check(r['executed']==r['approvedForReplay']and r['expected']==want['language'],tag)
                if r['executed']:check(r['exact'] and r['checkedValue']==want['result'] and r['caption'].strip(),tag)
            else:check(not r['executed']and r['expected']==want,tag)
        check(tuple(sum(r[k]for r in items)for k in ('native','title','route','exact','executed'))==
              ((12,12,12,10,7)if replay else(10,10,9,9,0)),'Recorded totals')
        if replay:
            check(not log['commands']and log['calls']==8 and log['isolated'],'Replay conditions')
            check({r['language']for r in items if r['executed']}=={'node','bun','python','powershell'},'Real runs by language')
    return len(names)
if __name__=='__main__':print(validate(Path(__file__).resolve().parents[1]))
