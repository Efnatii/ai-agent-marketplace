const recordsNames={separation:'Запас времени',inputs:'Входы',selector:'Выбор режима',function:'Функция',guard:'Отказ',mutex:'Блокировка',supply:'Питание',settle:'Установление',hardware:'Исполнение',pulse:'Выдержка',analog:'Порог',review:'Согласование',citation:'Связь с источником'};
const changesNames={add:'Дополнить',clarify:'Уточнить',replace:'Заменить',cancel:'Отменить'};
const judgment={accepted:'Принято',pending:'Ожидает решения',rejected:'Отклонено'};
const rowList=Object.values(D.history);
function registry(){
 const searchId=req&&D.history[req]?req:(Object.keys(proof).find(k=>proof[k].state!=='passed')||D.active[0]||Object.keys(D.history)[0]);
 if(!searchId){title('Требования','Нет записей в текущем снимке');return pad('Нужны требования уровня P0.')}
 req=searchId;
 const rec=D.history[searchId],test=proof[searchId],check=rec.check||{},e=test?.evidence||{},area=D.bindings[searchId]||[];
 title('Почему принято решение','Исходный текст, изменения, логика и свидетельства для одной ревизии.',
    choice('req',rowList.map(r=>[r.id,r.id+' · '+crop(r.text,27)]),searchId,'Основание'));
 const order=[...rowList].sort((a,b)=>(a.level||0)-(b.level||0)||a.id.localeCompare(b.id,'ru',{numeric:true}));
 const number=state=>Object.values(proof).filter(p=>p.state===state).length;
 const ledgerStats=grid(stat('Действуют',D.active.length),stat('Прошли',number('passed'),'inkgood'),stat('Нарушены',number('failed'),'inkbad'),stat('Открыты',number('open'),'inkwarn'));
 const rows=order.map(r=>{
   const item=proof[r.id],live=D.active.includes(r.id);
   const note=!live?badge(r.action?judgment[r.state]:'Заменено'):(item?verdict(item.state):badge('Не проверено','warn'));
   return tr([`<div class="key">${H(r.id)}</div><small>P${r.level||0}</small>`,`<b>${H(recordsNames[r.check?.kind]||changesNames[r.action])}</b><div class="dim">${H(crop(r.text,95))}</div>`,note],'req',r.id,searchId===r.id)
 }).join('');
 const attrs=`<div class="between">${badge('P'+(rec.level||0)+' · '+searchId,'blue')}${test?verdict(test.state):badge('Нет автоматического итога')}</div><hr>
 <h2>${H(rec.text)}</h2><p>${H(rec.source)} · ${H(rec.address)} · ред. ${H(rec.edition)}</p>`;
 const history=rowList.filter(r=>r.target===searchId);
 let explain=rec.action?`<div class="note">${H(changesNames[rec.action])} ${rec.target?button('req',rec.target,rec.target,'link'):'без замены'} · ${H(judgment[rec.state])}<p>${H(rec.reason)}</p>${H(rec.review||'')}</div>`:'';
 for(const change of history)explain+=`<p>${button('req',change.id,change.id,'link')} · ${H(changesNames[change.action])} · ${H(judgment[change.state])}</p>`;
 if(test){
   explain+='<hr>'+label('Свидетельство · '+(q?short(v):'до синтеза'));
   if(e.formal)explain+=kv('Проверка Z3',e.formal.ok?'Противоречий нет':e.formal.status==='unknown'?'Нет вывода':'Есть контрпример');
   if(e.formal?.witness)explain+=flag(Object.entries(e.formal.witness).map(([n,b])=>n+'='+Number(b)).join(' · '),'danger');
   if(e.pins)explain+=kv('Связность по выводам',e.pins.ok?'Подтверждена':'Не совпала');
   const fields={rows:'Состояний',cases:'Проверок отказа',violations:'Нарушений',steady:'Устойчивые режимы',points:'Электрических точек',count:'Пар порогов',valid:'Допустимые пары',tests:'Проверки датчика',selected:'Профиль',margin:'Запас, мс',transitions:'Переходы',transition_errors:'Нарушения при смене'};
   if(e.routes!=null){fields.routes='Траектории схемы';fields.checks='Точки на выходах'}
   for(const [key,text]of Object.entries(fields))if(e[key]!=null)explain+=kv(text,fmt(e[key]));
   if(e.measured)explain+=kv('Время, мс',fmt(e.measured[0])+' из '+fmt(e.limit));
   if(e.text)explain+=flag(e.text);
   if(e.example?.path)explain+=flag(e.example.path.join(' → '),'danger');
   if(check.kind==='separation'&&e.checked!=null){
     explain+=kv('Задано',fmt(e.minimum_us)+' мкс')+kv('Переходов',fmt(e.checked))+kv('Крайних режимов',fmt(e.probes));
     for(const [name,x]of Object.entries(e.worst||{}))explain+=kv('Минимум · '+name,x?fmt(x.gap_us)+' мкс':'Нет пары')
   }
   if(e.source==='necessary_conditions')explain+=button('checkPage','gate','Почему подбор остановлен','link');
   const dest=({separation:'reserve',pulse:'time',supply:'power',guard:'faults',analog:'sensor',settle:'time',mutex:'transfer',hardware:'library',inputs:'power'})[check.kind];
   if(dest&&net)explain+=`<div style="margin-top:8px">${button('detail',dest,'Открыть проверку','compact')}</div>`;
   if(check.expr)explain+=`<div class="note">${label('Критерий P0 / P1')}<div class="mono">${H(check.output+' = '+check.expr)}</div></div>`
 }
 if(area.length)explain+='<hr>'+label('Затронутая логика P3')+area.map(k=>{
    const logic=D.logic[k];
    return logic?`<div style="margin-top:8px">${net?button('el','Y.'+k,k,'compact'):H(k)} <code>${H(logic.expr)}</code></div>`:''
 }).join('');
 if(e.contacts?.length)explain+='<hr>'+label('Группы схемы')+`<div class="pills">${e.contacts.map(k=>button('el',k,k,'compact')).join('')}</div>`;
 if(check.rules)explain+=`<hr>${check.rules.map(k=>button('req',k,k,'link')).join(' · ')}`;
 explain+=`<hr><details><summary>Точный критерий и запись проверки</summary><div class="code">${H(JSON.stringify({check,evidence:e},null,1))}</div></details>`;
 return split(cols(ledgerStats,`<section class="card" id="requirements">${table(['ID','Условие','Итог'],rows)}</section>`),pad(`<div class="break">${attrs+explain}</div>`),true)
}
function catalog(){
 const devs=Object.values(net?.devices||{}),stock=S.options.catalog,lib=Object.values(D.cards);
 if(!D.cards[book])book=devs[0]?.code||stock[0]||lib[0].code;
 const card0=D.cards[book],used=devs.filter(d=>d.code===book),app=stock.includes(book);
 title('Библиотека оборудования','Одна карточка описывает исполнение. Функция и выводы зависят от места в схеме.');
 const layout=lib.sort((a,b)=>Number(stock.includes(b.code))-Number(stock.includes(a.code))||a.code.localeCompare(b.code)).map(a=>{
   const count=devs.filter(d=>d.code===a.code).length,allowed=stock.includes(a.code);
   return `<button type="button" class="tile ${a.code===book?'on':''}" data-do="book" data-key="${H(a.code)}">
    <div class="between"><span class="key">${H(a.code)}</span>${badge(count?count+' шт.':allowed?'Разрешено':'Вне подбора',count?'good':allowed?'blue':'')}</div>
    <b>${H(a.designation)}</b><div class="sub">${H(a.article)}</div>
    <div class="keyline"><span>Ширина</span>${fmt(a.mm)} мм</div>
    <div class="keyline"><span>Группы</span>${a.groups.length} · ${H(a.contact)}</div></button>`
 }).join('');
 let specs=`<div class="between"><h2>${H(book)} · ${H(card0.designation)}</h2>${badge(app?'В поиске':'Вне поиска',app?'blue':'')}</div>
 <p class="dim">${H(card0.article)} · ${H(card0.page)}</p>`+
 kv('Диапазон катушки',span([card0.umin,card0.umax])+' В')+kv('Типовой ток',fmt(card0.ma_typ)+' мА')+
 kv('Срабатывание',(card0.time_basis==='upper'?'до ':'')+span(card0.on_ms||[card0.operate_typ_ms,card0.operate_typ_ms])+' мс')+
 kv('Отпускание',(card0.time_basis==='upper'?'до ':'')+span(card0.off_ms||[card0.release_typ_ms,card0.release_typ_ms])+' мс')+
 kv('Пределы контакта',span([card0.lower_ma,card0.upper_ma])+' мА')+kv('Цена',fmt(card0.price));
 specs+=`<p class="sub">${H(card0.basis)}</p>${flag(card0.restriction)}
    <div class="items">${card0.functions.map(k=>badge(role[k],'blue')).join('')}</div>
    <hr>${label('Доступные группы')}${table(['Общий','НЗ','НО'],card0.groups.map(g=>tr(g.map(n=>H(n||'—')))).join(''),'table-tight')}<p>${H(card0.coil)}</p>
    <a href="${H(card0.link)}" rel="noreferrer noopener" target="_blank">Перейти к источнику ↗</a>`;
 if(used.length)specs+=`<hr><h3>Назначение в ${H(short(q.id))}</h3>${used.map(d=>`<div class="note">${button('el',d.id,d.id,'link')} · ${H(d.coil.join(' → '))}
   ${d.uses.map(name=>net.contacts.find(t=>t.id===name)).map(t=>kv(t.pins.join('–')+' '+(t.kind==='no'?'НО':'НЗ'),t.owner+' · '+role[t.role])).join('')}</div>`).join('')}`;
 return split(cols(`<div class="cards">${layout}</div>`,card(strip('<h2>Способы реализации</h2>')+table(['Условие','Построение','Ограничение'],D.recipes.map(p=>tr([H(p.formal),H(p.method),H(p.requires)])).join('')))),pad(`<div class="break">${specs}</div>`),true)
}

function trace(){
 const saved=Object.entries(D.cache),reused=saved.filter(k=>k[1]).length,opt=S.options;
 title('Как воспроизвести результат','Изменение формулы или ограничений создаёт следующую редакцию. Просмотр не меняет проект.');
 const info=`<div class="between"><h2>${H(D.name)}</h2>${verdict(S.status)}</div>`+
 kv('Редакция',D.revision+' из '+D.latest)+kv('Сборка',D.build||'Предварительная')+kv('Сохранена',D.at)+
 kv('Зерно поиска',opt.seed)+kv('Рабочие процессы',opt.workers)+kv('Раунды',opt.rounds)+
 kv('Предел ветвей',opt.budget)+kv('Предел переходов',fmt(opt.transition_limit))+
 kv('Аппараты',opt.catalog.join(' · '))+kv('Приоритеты',opt.objectives.map(k=>objective[k]).join(' → '))+
 `<p class="note">${H(D.note)}</p>${D.pins.map(x=>kv(x.name,'Ред. '+x.revision+' · '+x.fingerprint.slice(0,10))).join('')}
 <details><summary>Все настройки запуска</summary><div class="code" style="white-space:pre-wrap">${H(JSON.stringify(opt,null,2))}</div></details>`;
 const stages=table(['Этап','В этой сборке'],saved.map(([k,z])=>tr([`<code>${H(k)}</code>`,badge(z?'Из кэша':'Пересчитано',z?'blue':'good')])).join(''),'table-tight');
 let right=pad(`<h2>Граница результата</h2><p>Применимость ограничена заданной моделью. Нет подтверждения для изготовления, монтажа и эксплуатации.</p>
 <p>Файл содержит расчётные данные этой сборки. Текущее состояние проекта проверяется командой verify.</p>
 ${flag('Типовые задержки не описывают разброс или дребезг. Нужны характеристики конкретного исполнения.')}
 <hr>${label('Состояние на момент экспорта')}<p>${D.current?'Действующая редакция':'Архив или незавершённая сборка'}</p>
 <p>Запись редакции</p><div class="code">${H(D.editor)}</div>
 <p>Отпечаток результата</p><div class="code">${H(S.result_stamp||'Вычисляется')}</div>
 <p class="sub">Отпечатки помогают выявить изменения при сравнении с исходником. Они не подтверждают авторство.</p>`);
 if(S.runtime)right+=pad(`<h2>Движок ${H(S.runtime.version)}</h2>${Object.entries(S.runtime.packages).map(([k,v])=>kv(k,v)).join('')}`);
 return split(cols(pad(info),grid(stat('Шагов',saved.length),stat('По прежним входам',reused),stat('Заново',saved.length-reused)),card(stages),
 card(strip('<h2>История расчётов</h2>')+table(['Сборка','Редакция','Время UTC','Запись'],D.builds.map(k=>tr([k.id,k.rev,H(k.at),H(k.identity.slice(0,12))])).join('')))),right,true)
}
