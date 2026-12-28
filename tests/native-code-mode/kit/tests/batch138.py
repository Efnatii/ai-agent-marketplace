"""Check a full list against the actual installed, transitive and custom modules.
The fake HTTP endpoint only supplies the test program, the App Server and Native are real."""
import sys
sys.dont_write_bytecode=True
from harness138 import Audit,check,pack,digest,load
def trial(label,name):
    a=Audit(label,name)
    a.log['test']=digest(__file__)
    older=load(a.folder/'locked/progress.json')
    newer=load(a.folder/'novel/progress.json')
    for evidence in (older,newer):
        check(evidence['accepted'] and evidence['inventory']==a.log['inventory'] and evidence['unchanged'],'installation')
    def get(report,key):
        row,=[r for r in report['rows'] if r['key']==key]
        check(row['ok']and row['want']==row['observed'],key)
        return row['want']
    expected=get(older,'matched-locked-packages')
    extra=[get(newer,'desktop-'+language)[:3] for language in ('node','bun','python','powershell')]
    queries=[
        'Получить поля CSV с заголовками и переносами в кавычках в Node.js',
        'Проверить в TypeScript округление сумм до копеек',
        'Прочитать формулы и стили в файле XLSX',
        'Показать листы Excel через PowerShell',
        'Заполнение кабельного лотка',
        {'query':'Прогноз закупок в TypeScript','language':'bun'},
        {'query':'Калибровка датчика температуры','language':'python'},
        'Резерв шкафа',
        'Исправить две строки файла через apply_patch',
        'Вызвать один инструмент сервиса MCP',
        'Параллельно прочитать данные из двух MCP',
        'Заполнение кабельного лотка']
    assert all(n.lower() not in pack(queries).lower() for _,n,_ in extra)
    wanted=expected+extra+['apply_patch','service_mcp','code_mode',extra[0]]
    with a.open(desktop=True):
        for i,order in enumerate((list(range(12)),[10,1,5,3,2,6,4,7,0,8,11,9])):
            body=[queries[k] for k in order]
            code='const queries='+pack(body)+r""";
const reply=await tools.mcp__native_js__js({title:'Найти средства для всех независимых проверок',op:'help',inputs:{queries},output_format:'raw'});
const data=reply.structuredContent;
if(reply.isError||data?.version!=="""+pack(a.log['version'])+r"""||data.results.length!==queries.length)throw Error('Unexpected batch');
text(JSON.stringify(data.results.map(({selection:s,route,hostTool})=>{
 if(!s)return route||hostTool;
 if(s.kind!=='library'||!s.usage)throw Error('Incomplete package selection');
 return [s.language,s.name,s.version]
})));"""
            rows,calls=a.execute('Сверить 12 маршрутов одним вызовом · '+str(i+1),code)
            a.expect('match-'+str(i),[wanted[k] for k in order],rows)
            a.expect('one-request-'+str(i),1,len(calls))
            a.expect('ordered-'+str(i),body,calls[0]['arguments']['inputs']['queries'])
    a.finish()
if __name__=='__main__':trial(*sys.argv[1:])
