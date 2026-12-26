"""Create the offline report from verified images, or check the embedded data offline."""
from pathlib import Path
from hashlib import sha256
import argparse, base64, json, re, sys
ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'evidence'
TARGET=ROOT/'docs/native-1.0.18.html'
TEMPLATE=ROOT/'tools/report118.html'
MARKER='__EVIDENCE__'
SAMPLE=ROOT/'plugins/native-code-mode/skills/native-execution/references/parameters.md'
def sha(raw):return sha256(raw).hexdigest()
def read(n):return json.loads((E/(n+'-118.json')).read_bytes())
def assemble(output=None):
    frames={}
    groups=[]
    def shot(place,caption,file,h):
        if output is not None:
            assert file.resolve()==file and file.is_relative_to(output)
            raw=file.read_bytes()
            assert sha(raw)==h
            frames[h]=base64.b64encode(raw).decode('ascii')
        place.append(dict(name=caption,sha=h))
    labels={'history118':'Ведомость','repeat118':'Повтор расчёта','stale118':'Устаревшая версия',
            'recovery118':'Передача stdout','values118':'Чтение части данных'}
    for run in read('desktop')[::-1]:
        panel=run['program']['windowWidth']
        loc=(output or ROOT)/'Native-Code-Mode/work/desktop-plugin'/('frames-'+str(run['attempt']))
        for i,o in enumerate(run['scenes']):
            name=o['name'][3:]
            title='Возврат к чату' if name=='history118'and i else labels[name]
            shots=[]
            note='Настоящее окно Codex с тестовой историей. Ширина виджета '+str(o['initialSize'][0])+' пикселей. Стрелки меняют снимки. Нажмите на изображение для просмотра в исходном размере.'
            groups.append(dict(name='Codex · '+title+' · '+str(panel)+' px',shots=shots,note=note,
                               first=9 if i==0 and panel==1120 else 0))
            shot(shots,'При открытии чата',loc/(o['name']+'-window.png'),o['full'])
            for row in o['tabs']:
                label,=row['selected']
                shot(shots,label['label'],loc/(o['name']+'-%02d.png'%row['idx']),row['sha256'])
    tests=read('browser')
    for kind,folder,caption in [('values','rcB','Форматы и данные'),('reuse','reuseB','История и повтор'),('errors','errorsB','Диагностика')]:
        shots=[]
        groups.append(dict(name='Chromium · '+caption,shots=shots,
           note='Снимок виджета из поставки в Chromium, без внешнего интерфейса Codex. Данные получены через локальное соединение MCP.'))
        for item in tests[kind]['observations']:
            title=item['tabs'][-1]['title'].rstrip('×\n ')
            shot(shots,title,(output or ROOT)/('ui-'+folder)/(item['key']+'.png'),item['sha256'])
    guide=SAMPLE.read_text('utf-8-sig')
    code,=[s for s in re.findall(r'\x60{3}javascript\n(.+?)\x60{3}',guide,re.S)if 'answer.values.subtotal'in s]
    assert sha(code.encode())==read('functional')['appserver']['sample']
    return dict(stats=read('performance'),pairs=read('paired'),example=code,gallery=groups,png=frames)
def content(doc):
    payload=json.dumps(doc,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    txt=TEMPLATE.read_text('utf8')
    assert txt.count(MARKER)==1
    return txt.replace(MARKER,payload).encode('utf8')
def verify():
    assert __debug__
    target=TARGET.read_bytes()
    doc=json.loads(target.split(b'id="material">',1)[1].split(b'</script>',1)[0])
    assert target==content(doc)
    images=doc.pop('png')
    expected=assemble()
    expected.pop('png')
    assert doc==expected
    hashes=[s['sha'] for g in doc['gallery']for s in g['shots']]
    assert len(hashes)==92 and set(hashes)==set(images)
    for h,b in images.items():
        raw=base64.b64decode(b,validate=True)
        assert raw.startswith(b'\x89PNG\r\n\x1a\n') and sha(raw)==h
    return len(hashes),len(images),len(target)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--images',type=Path)
    a=p.parse_args()
    if a.images:
        f=a.images.resolve(strict=True)
        assert f/'Native-Code-Mode'==ROOT and TARGET.resolve()==TARGET
        TARGET.write_bytes(content(assemble(f)))
    print('Снимки по порядку, уникальные PNG, размер HTML в байтах',*verify())
