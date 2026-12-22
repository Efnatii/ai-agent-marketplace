"""Verify the six extents against the actual byte-level MCP assets and visible DOM in stock Desktop."""
from pathlib import Path
import sys,json,re,base64,hashlib
root=Path(__file__).resolve().parents[1]
desk=root/'work/desktop-plugin'
read=lambda f:json.loads(f.read_text('utf-8-sig'))
sha=lambda b:hashlib.sha256(b).hexdigest()
def decode(raw):return base64.b64decode(raw,validate=True)
def require(cond,problem):
    if not cond: raise AssertionError(problem)
def readback(n):
    assert __debug__ and n.isdecimal()
    control=read(desk/('guard-'+n+'.json'))
    screen=read(desk/('frames-'+n)/'renderer.json')
    proof=read(desk/('desktop-launch-'+n+'.json'))
    require(control['accepted'] and proof['passed'] and proof['exited'] and control['signed'],'Launch integrity')
    require(control['historyCheck']['pages']['intact'] and not control['testFocused'] and control['currentDesktopPreserved'],'Window or chat identity')
    s=next(x for x in screen['scenes'] if x['name']=='pages')
    require(s['matched']['visibility']=='visible' and s['matched']['byCaption'],'Inactive guest')
    file=desk/s['source'];journal=read(file)
    require(journal['thread']==s['thread'] and journal['name']==s['name'],'Thread mismatch')
    calls=[x for x in journal['ops']if x['type']=='mcpToolCall']
    require(len(calls)==7 and all(x['status']=='completed' for x in calls),'Missing MCP call')
    summary,retained=[json.loads(r[-1]['text'])for r in journal['replies']]
    require(retained['confirmed'] and retained['value']==summary['last']=='КОНЕЦ-P42','No cross-cell persistence')
    tabs=[x for x in s['tabs']if x.get('pages')]
    require(len(tabs)==1 and len(tabs[0]['pages'])==6,'Extra or missing reading tab')
    shown={int(re.search(r'часть (\d+)',r['header'])[1]):r for r in tabs[0]['pages']}
    require(sorted(shown)==list(range(1,7)),'Missing or repeated part')
    if int(n)>=19:
        require(list(shown)==list(range(1,7)),'Reverse visual order')
        require(any(tab['selected'] and tab['label']=='Дочитать Э7 · 6 частей' for tab in tabs[0]['tabs']),'Wrong caption')
    expected=(''.join(f'{i:04d} · Э7 · Точка контроля\r\n' for i in range(4200))+'КОНЕЦ-P42\r\n').encode()
    full=bytearray()
    joined=''
    checksum=sha(expected)
    evidence={'attempt':int(n),'renderer':control['renderer'],'app':screen['app'],'archive':journal['archive'],
              'inventory':control['inventory'],'input':sha(file.read_bytes()),'source':checksum,'seen':[],
              'count':len(expected),'callCount':len(calls),'viewCount':len(tabs),'delivered':summary,'retained':retained}
    carry=b''
    for i,op in enumerate(calls[1:],1):
        col=shown[i]
        value=op['arguments']
        require(op['server']=='native_js' and op['tool']=='js' and value['title']=='Дочитать Э7 · часть '+str(i),'Wrong operation')
        uri,=[c['uri']for c in op['result']['content'] if c['type']=='resource_link' and c['name']=='stdout']
        require(uri.startswith('data:application/json;base64,'),'Unexpected content')
        record=json.loads(decode(uri.split(',')[1]))
        start=record['offset']
        body=decode(record['base64'])
        stop=start+len(body)
        require(value['offset']==start==len(full) and body==expected[start:stop] and len(body)>0,'Gap or overlap')
        require(record['sha256']==checksum and record['bytes']==len(expected),'Stale page')
        require(record['next_offset']==(stop if stop<len(expected) else None),'Wrong next cursor')
        full.extend(body)
        utf8=record.get('utf8')or{}
        skip=utf8.get('skip',0)
        require(body[:skip]==carry,'Mismatched split character')
        carry=decode(utf8.get('tail',''))
        readable=(body[skip:]+carry).decode('utf-8','strict')
        joined+=readable
        tab=col['full']
        require(tab['sha256']==sha(readable.encode()) and tab['utf8Length']==len(readable.encode()),'Incorrect rendered bytes, page '+str(i))
        require(col['expanded'] and col['first']['bars']==tab['bars']==1 and not tab['nav'] and not col['first']['nav'],'Duplicate controls or repeat preview')
        require(tab['end']==readable[-65:] and tab['start']==readable[:55],'Displayed boundary')
        caption=col['header'].replace('\xa0','').replace('\u202f','')
        require(f'{start+1}–{stop} из {len(expected)}' in caption,'Range mismatch')
        evidence['seen'].append(dict(page=i,offset=start,bytes=len(body),end=stop,transferred=sha(body),displayed=tab['sha256'],
             title=value['title'],firstChars=tab['start'][:24],tail=tab['end'][-24:],skip=skip,carry=len(carry),rails=tab['bars']))
    require(not carry and full==expected==joined.encode('utf8'),'Cross-page mismatch')
    require(summary==dict(pages=6,bytes=len(expected),rows=4201,digest=checksum,last='КОНЕЦ-P42'),'Model-visible fields differ')
    evidence['widget']=sha(joined.encode())
    evidence['agent']=sha(bytes(full))
    evidence['ok']=True
    out=root/'evidence'/('pages-'+n+'.json')
    serial=json.dumps(evidence,indent=2,ensure_ascii=False)
    if out.exists():assert out.read_text('utf8')==serial
    else:out.write_text(serial,'utf8')
    print(n,len(full),checksum,'6 pages, byte exact, 1 reading tab, 1 rail per page, 0 duplicates')
if __name__=='__main__':readback(sys.argv[1])
