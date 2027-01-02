'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const {runInNewContext}=require('node:vm');
const source=name=>readFileSync(join(__dirname,'../settings/canvas/nodes/'+name+'.fn'),'utf8');
function fragment(name,from,until){
  const text=source(name),a=text.indexOf(from),b=text.indexOf(until,a+1);
  assert.ok(a>=0&&b>a);
  return text.slice(a,b);
}
const fx=runInNewContext(
  source('attest')+'\n'+fragment('engines','function partitionPrompts(','function promptForGPT(')+'\n'+
  fragment('synthesis','function digestParts(','function compose(')+'\n;({checkDraft,digestParts,partitionPrompts,piecesOf})',
  {compact:x=>String(x).replace(/\s+/g,' ').trim()});
const packet={leadParts:[{card:7,line:1,text:'Помещение 1. Можно 12 А. Напряжение 220 В. Остаток 10 шт. Цена 1 400 руб.'}],
  sources:[{card:7,title:'Образец'}],questions:[{hits:[7],title:'Какие условия?'}],summary:{segments:1}};
const draft=(text,x=packet)=>fx.checkDraft({valid:true,text},x);
test('Черновик проверяется по номеру источника, количествам, адресам и единицам',()=>{
  for(const s of ['Цена 1400 ₽, остаток 10 шт. [7]','[7] Сила тока 12 ампер.','Допускается 12 А в помещении 1 при 220 В. [7]',
      'В помещении 1 в наличии 10 шт. [7]','Допустимый ток 12 A. [7]']){
    const ai=draft(s);
    assert.equal(ai.screened,true,s+' '+ai.risks);
    assert.equal(ai.evidence[0].refs[0].line,1);
  }
  for(const s of ['При 220 А. [7]','Можно 12 см. [7]','Ток 12 В. [7]','Цена 10 рублей. [7]',
    'Цена не указана. [7]','Остаток 10 шт. [8]','На странице 1. [7]','При 280 В. [7]','Ток 12 А. [7] Исключений нет.']){
    const ai=draft(s);
    assert.equal(ai.valid,false,s);
    assert.equal(ai.text,'');
    assert.equal(ai.evidence.length,0);
  }
});
test('Два источника в коротком задании требуют обе ссылки',()=>{
  const packet2={...packet,context:[{card:8,text:'При монтаже зазор 45 мм.',line:4}],sources:[...packet.sources,{card:8,title:'Правила'}]};
  assert.equal(draft('Допустим ток 12 А. [7]',packet2).valid,false);
  assert.equal(draft('Зазор 45 мм. [7] Сила тока 12 А. [8]',packet2).valid,false);
  assert.equal(draft('Допустим ток 12 А. [7] Зазор при монтаже 45 мм. [8]',packet2).screened,true);
});
test('Разбиение и сборка не теряют длинные фрагменты, переносы или символы за пределами BMP',()=>{
  const raw='абв'.repeat(1633)+'💡сенсор \n'+'☀🛰'.repeat(25000)+'a b  '.repeat(2048);
  const parts=Array.from(fx.piecesOf(raw,4900));
  assert.equal(parts.join(''),raw);
  assert.ok(parts.every(p=>p.length<=4900&&!/^[\uDC00-\uDFFF]|[\uD800-\uDBFF]$/.test(p)));
  const groups=fx.partitionPrompts(parts,10000,3,p=>p.length);
  assert.ok(groups.every(g=>g.length<=3&&g.join('').length<=10000));
  assert.equal(groups.flat().join(''),raw);
});
test('Равные выводы на разных страницах не склеиваются. Пропуск между частями сохраняется',()=>{
  const qs=Array.from({length:501},(_,i)=>({id:i+1,facts:[{card:1,line:i===4?8:7,text:'Шаг 25 мм'}]}));
  qs[10].missing=['сведения'];
  const rows=fx.digestParts(qs);
  assert.equal(rows.length,2);
  assert.equal(rows[0].sections,'1–4, 6–10, 12–501');
  assert.equal(rows[0].count,499);
  assert.equal(rows[1].sections,'5');
});
