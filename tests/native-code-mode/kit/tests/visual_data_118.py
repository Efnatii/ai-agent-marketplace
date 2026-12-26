"""Only local test inputs. Seed real, durable Code Mode items with the App Server."""
from pathlib import Path
import sys,json,re
sys.dont_write_bytecode=True
from values_server_118 import prefix,begin
from seed_desktop import seed

def scenes(root):
    skill=(root/'plugins/native-code-mode/skills/native-execution/references/parameters.md').read_text('utf8')
    sample,=[s for s in re.findall(r'\x60{3}javascript\n(.+?)\x60{3}',skill,re.S)if 'answer.values.subtotal'in s]
    select=begin+'''
const {versions}=await call({title:'Сохранить ведомость',values:'put',inputs:{заказ:{цены:[17,42,31,84]}}});
const result=await call({title:'Уточнить цены позиций 2 и 3',values:'read',load_parts:{
  выборка:{name:'заказ',version:versions.заказ,path:['цены'],start:1,count:2}}});
if(result.values.выборка.join()!=='42,31')throw Error('selection changed');
text(result.values.выборка);
'''
    stream=begin+'''
let t=await call({title:'Подготовить текст расчёта',language:'python',code:'print(42,end="")',yield_after_ms:15000});
if(t.state==='running')t=await call({title:'Дождаться результата',job_id:t.job_id,wait_ms:15000});
const receipt=await call({title:'Сохранить выходные данные расчёта',values:'capture',job_id:t.job_id,stream:'stdout',save_as:'сумма'});
if(receipt.source.bytes!==2)throw Error('incorrect stream length');
text(receipt.source.bytes);
'''
    history=[begin+'''
const out=await call({title:'Проверить строку ведомости №%d',language:'python',code:'print(native_values["unit"] * 3)',inputs:{unit:%d},yield_after_ms:15000});
if(out.state!=='completed'||out.stdout.text.trim()!=='%d')throw Error('out of sequence');
text(%d);
'''%(i,i,3*i,3*i) for i in range(1,13)]
    stale=begin+'''
const {versions}=await call({title:'Сохранить исходные цены',values:'put',inputs:{цены:[17,42,31,84]}});
await call({title:'Уточнить ведомость',values:'put',inputs:{цены:[18,42,31,84]},if_version:versions.цены});
const err=await native({title:'Проверить прежнюю редакцию',values:'read',load_versions:versions});
if(!err.isError)throw Error('stale input accepted');
text("Устаревшая версия отклонена");
'''
    repeat=begin+'''
const {versions}=await call({title:'Сохранить выборку',values:'put',inputs:{ставки:[17,42,31,84]}});
const load_parts=start=>({часть:{name:'ставки',version:versions.ставки,start,count:2}});
const one=await call({title:'Посчитать первую пару',language:'python',code:'print(sum(native_values["часть"]))',code_ref:'sumord',load_parts:load_parts(0),yield_after_ms:15000});
const two=await call({title:'Повторить расчёт для второй пары',edit:{action:'rerun',ref:'sumord'},load_parts:load_parts(2),yield_after_ms:15000});
if(one.stdout.text.trim()!=='59'||two.stdout.text.trim()!=='115'||two.source_revision.version!==1)throw Error('unexpected values');
text([59,115]);
'''
    return {'stale118':('Защита от устаревших цен',[stale]),'repeat118':('Повтор расчёта по новой выборке',[repeat]),
        'values118':('Цены выбранных позиций',[select]),
        'recovery118':('Сохранение результата без повторного чтения',[stream]),
        'history118':('Возврат к истории ведомости',history+[prefix+sample])}
if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    setup=scenes(root)
    seed(root/'work/desktop-plugin',sys.argv[1:] or list(setup),cases=setup)
