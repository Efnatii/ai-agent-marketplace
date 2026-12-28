// Keep the eligibility of a branch distinct from the number of trials.
let checkPage='functions',focusFn='';
const stageFacts=()=>q?R[q.progress]||null:S.progress||null;
const linkTypes={drive:'Катушка',feed:'Питание',equivalent:'Логическая подстановка',shared:'Общий якорь'};
const reasonLabel=k=>({startup:'Подача питания',screen:'Смена входов',transfer:'Переход',separation:'Запас времени',deadline:'Отклик',weld:'Залипание'}[k]||why[k]||k);
const causeName=x=>String(x||'').split('/').map((v,i)=>i?v:reasonLabel(v)).join(' · ');
const knownBranch=(id,key)=>C.some(c=>c.id===id&&(!key||c.inputs===key));
const jumpPrior=(id,key)=>knownBranch(id,key)?button('jump',id,short(id),'link'):badge('Архив · '+id);
function attemptNote(c){
 const x=c.decision||{},reasons={timing:'Изменён профиль задержек',hardware:'Изменён состав оборудования',replace_principle:'Другой принцип реализации',reuse:'Есть ранее рассчитанный результат'};
 if(c.state==='skipped')return flag(why[x.reason]+'. Испытание пропущено.','warn')+
    kv('Причина',causeName(x.label))+kv('Затронуто',(x.area||[]).join(', '))+
    `<p>Последнее наблюдение ${jumpPrior(x.previous,x.previous_key)}</p>${button('checkPage','attempts','Открыть журнал повторов →','link')}`;
 let text=c.origin?`<p>Повторный синтез по рецепту ${H(c.origin)}. ${S.carry?.identical?'Назначения совпали.':'Назначения проверены заново.'}</p>`:'';
 if(x.action==='reuse')text+=badge('Ранее рассчитан','blue');
 if(x.action==='retry'&&x.checks?.length){
   const kinds=[...new Set(x.checks.map(a=>reasons[a.action]))].filter(Boolean);
   text+=`<div class="note">${kinds.map(H).join(' · ')}<br>${button('checkPage','attempts','Почему разрешён повтор','link')}</div>`;
 }
 return text
}
function scoreCard(){
 const p=stageFacts(),g=S.feasibility;
 if(!g&&!p)return '';
 const revised=q?.id===S.leader?S.delta:q?.delta;
 const left=pad(`<div class="between"><h2>Функции с проверенными связями</h2>${button('checkPage','functions','Как проверены →','link')}</div>`+
   grid(stat('Подтверждено',p?fmt(p.count)+' / '+p.total:'—',p&&p.count===p.total?'inkgood':''),
    stat('Связи',p?.connections.length?p.connected+' / '+p.connections.length:'—'),stat('Переходы',p?.verified_transitions?fmt(p.verified_transitions):'—'),
    stat('Без повтора',S.policy?.stopped?.length??'—'))+
   (!p&&q?attemptNote(q):'')+
   (g?.conflicts?.length?g.conflicts.map(it=>flag(conflictText(it),'danger')).join(''):'')+
   `<div class="between">${button('checkPage','gate','Проверка до перебора','link')}${revised?button('checkPage','delta','Подтверждения  +'+revised.gained.length+' / −'+revised.lost.length,'link'):button('checkPage','attempts','Журнал повторов','link')}</div>`);
 return left
}
function compareEvidence(a,b){
 if(!a?.complete||!b?.complete)return '';
 const list=(label,items,cl)=>`<div>${badge(label+' · '+items.length,cl)}<p class="mono">${H(items.join(' · ')||'—')}</p></div>`;
 return pad(`<h2>Функции и нерешённые условия</h2><div class="grid">${list('Подтверждены впервые',b.complete.filter(n=>!a.complete.includes(n)),'good')}${list('Потеряны',a.complete.filter(n=>!b.complete.includes(n)),'danger')}${list('Отказы сохраняются',b.problems.filter(n=>a.problems.includes(n)),'warn')}${list('Отказы устранены',a.problems.filter(n=>b.requirements.includes(n)),'blue')}</div>`)
}
function conditionList(ids,cls){
 return `<div class="pills">${ids.map(k=>button('req',k,k,cls||'compact')).join('')}</div>`
}
function conflictText(z){
 const words={timer_domain:'Нет уставки с заданными выдержками и приоритетом STOP',
  sensor_domain:'Нет пары порогов с требуемым запасом от дребезга',no_observer:'Нет разрешённого исполнения для '+(z.signals||[]).join(', '),
  width_floor:'Минимальная ширина',current_floor:'Минимальный ток при пиковом режиме',incompatible_floors:'Условия по ширине и току несовместимы'};
 return (words[z.reason]||z.reason)+(z.unit?' '+fmt(z.minimum)+' '+z.unit+' при лимите '+fmt(z.limit)+' '+z.unit:'')
}
function gateView(){
 const g=S.feasibility;
 if(!g)return pad('Проверка области поиска ещё не закончена.');
 const viable=g.ok&&F.ok;
 let info=pad(`<div class="between"><h2>Условия до подбора оборудования</h2>${badge(viable?'Перебор разрешён':'Перебор остановлен',viable?'good':'danger')}</div>`+
 grid(stat('Не менее входов',g.minimum_signals),stat('Ширина от, мм',fmt(g.minimum_width),g.minimum_width>g.max_width?'inkbad':''),
 stat('Лимит, мм',fmt(g.max_width)),stat('Пик от, мА',fmt(g.minimum_peak),g.minimum_peak>g.max_current?'inkbad':''),stat('Лимит, мА',fmt(g.max_current)))+
 g.conflicts.map(x=>flag(conflictText(x),'danger')+(x.ref?atCondition(x.ref):'')).join('')+
 (!F.ok?flag('Требования и формальное описание расходятся либо не удалось получить доказательство.','danger'):'')+
 `<p class="sub">${H(g.scope)} Прохождение этой проверки позволяет начать поиск. Пригодность подтверждается испытаниями конкретного варианта.</p>`);
 const rows=Object.entries(g.timer_windows||{}).flatMap(([out,t])=>t.alternatives.map(item=>
   tr([atCondition(t.ref),H(out),policyName[item.policy],item.stop_first?'Да':'Нет',fmt(item.low),fmt(item.high),badge(item.count,item.count?'good':'danger')])));
 if(rows.length)info+=card(strip('<h2>Допустимые уставки до симуляции</h2><small>мс · включительно</small>')+
 table(['Основание','Выход','Отсчёт','STOP первым','Минимум','Максимум','Допустимо'],rows.join(''))+
 `<p class="pad sub">Область задаёт пересечение ограничений без паузы и с паузой. Пустой диапазон исключает вариант. Строгое «дольше» требует следующей целой миллисекунды.</p>`);
 const bands=Object.entries(g.sensor_windows||{});
 if(bands.length)info+=card(strip('<h2>Возможность разделить пороги</h2>')+
 table(['Основание','Вход','Нижний от','Верхний до','Разрыв от','Достижимо'],bands.map(([n,t])=>tr([atCondition(t.ref),H(n),fmt(t.low),fmt(t.high),fmt(t.minimum)+' '+H(t.unit),badge(t.ok?'Да':'Нет',t.ok?'good':'danger')])).join('')));
 const pick=pad(`<h2>Необходимые различия входов</h2><p>Если два режима требуют разных выходов, схема должна различить хотя бы один вход каждой строки.</p>`+
 table(['Режимы','Изменилось'],g.distinguish.map(k=>tr([k.start+' → '+k.end,H(k.changing.join(' или '))])).join(''))+
 `<hr>${label('Минимальные наборы входов')}${g.observers.map(x=>`<div class="note">${H(x.signals.join(' · '))}<br>${x.missing.length?'Нет исполнения · '+H(x.missing.join(', ')):fmt(x.minimum_width)+' мм · '+fmt(x.minimum_peak)+' мА · № '+x.peak_row}</div>`).join('')}`);
 return split(cols(info),pick)
}
function benchView(b){
 if(!b||!R[b.stage])return '';
 const rec=R[b.stage],cols=rec.inputs,signal=rec.output;
 const lead=strip(`<h2>${H(signal)} · автономная проверка</h2>${badge(b.ok?'Пройдена':'Отказ',b.ok?'good':'danger')}`);
 const stat=pad(kv('Питание',rec.feed||'24 В')+
     kv('Проверено сочетаний',rec.state_count)+kv('Обязательных отказов',rec.fault_count)+
     kv('Результат',D.cache[b.stage]?'Восстановлен по зависимостям':'Рассчитан в этой сборке')+
     `<p class="sub">Соседние функции заменены их ожидаемыми состояниями. Путь проверен по выводам контактных групп. Общая схема и переключения проверяются отдельно.</p>`+
     (rec.issues.length?flag('Обнаружен отказ в границах функции. Проверьте назначение выводов и состояния.','danger'):''));
 const body=rec.traces.map(row=>tr([...cols.map(n=>row.inputs[n]?'1':'0'),Number(row.expected),
     badge(Number(row.observed),row.expected===row.observed?'good':'danger'),
     row.path.length?row.path.map(H).join(' → '):'—'])).join('');
 return card(lead+stat+table([...cols,'Требуется','Получено','Путь'],body))
}
function functionView(){
 const p=stageFacts();
 if(!p||!p.id)return !q?gateView():pad(`<h2>Испытаний этой ветви нет</h2>${attemptNote(q)}${button('go','search','Дерево решений →','link')}`);
 if(!p.functions[focusFn])focusFn=D.order.find(n=>!p.functions[n]?.passed)||D.order.find(n=>D.functions[n].role==='control')||D.order[0];
 const f=p.functions[focusFn];
 const rows=D.order.map(n=>{
    const item=p.functions[n],a=item.failed.length+item.open.length;
    return tr([`<b>${H(n)}</b><br><small>${H(D.logic[n].title)}</small>`,fmt(item.groups.length),
      (item.requirements.length-a)+' / '+item.requirements.length,
      item.connections.filter(i=>p.connections[i].ok).length+' / '+item.connections.length,
      badge(item.passed?'Подтверждена':item.failed.length?'Отказ':'Не доказана',item.passed?'good':item.failed.length?'danger':'warn')],'pickFunction',n,n===focusFn)
 }).join('');
 const intro=pad(grid(stat('Функции',p.count+' / '+p.total,p.count===p.total?'inkgood':'inkwarn'),
 stat('Проверены связи',p.connected+' / '+p.connections.length),stat('Переходы',fmt(p.verified_transitions)))+
 `<p class="sub">В зачёт входят функции с назначенными группами, выполненными обязательными условиями, проверенными связями и полным набором переходов в рамках модели.</p>`);
 const links=f.connections.map(i=>{
   const a=p.connections[i],contact=a.relay?button('el',a.relay,a.relay,'link'):H(a.groups.join(', ')||(a.kind==='feed'?'От выхода '+a.source:'Подстановка'));
   return tr([H(a.source),a.kind==='shared'?'↔':'→',H(a.target),H(linkTypes[a.kind]),contact,badge(a.ok?'Да':'Нет',a.ok?'good':'warn')])
 }).join('');
 const map=card(strip(`<h2>${H(focusFn)} · стыки</h2>${button('el','Y.'+focusFn,'Показать на схеме','compact')}`)+table(['Источник','','Получатель','Как связано','Группы','Проверено'],links));
 const detail=pad(`<h2>${H(D.logic[focusFn].title)}</h2><p class="mono">${H(focusFn+' = '+D.logic[focusFn].expr)}</p>${linksFor(focusFn)}<hr>`+
 kv('Состояния и события',names[f.own])+
 (f.failed.length?label('Нарушены')+conditionList(f.failed,'danger'):'')+(f.open.length?label('Пока открыты')+conditionList(f.open,'warn'):'')+
 label('Все основания')+conditionList(f.requirements)+
 `<hr><div class="pills">${button('go','transfer','Смена входов','compact')}${button('go','power','Токи и напряжения','compact')}${button('go','faults','Отказы','compact')}${d.separation?.complete?button('go','reserve','Запас времени','compact'):''}</div>`+
 (!p.verified_transitions?flag('Общий прогон всех переходов отсутствует. До него отдельные успехи не засчитываются.'):''));
 return split(cols(intro,card(table(['Функция','Группы','Условия','Связи','Итог'],rows)),map,benchView(f.bench)),detail)
}
function changesView(){
 const main=q?.id===(S.leader||S.example)||!q;
 const dlt=main?S.delta:q.delta;
 if(!dlt)return pad(flag('Нет прежней сопоставимой проверки этой ветви. Для произвольной пары откройте сравнение.')+button('go','comparison','Сравнить','link'));
 const boxes=(keys)=>keys.map(([k,name,tone])=>{
    const a=dlt[k]||[];
    const items=a.map(n=>D.functions[n]?atFunction(n):D.history[n]?atCondition(n):badge(n));
    return `<div class="note">${badge(name+' · '+a.length,a.length?tone:'')}<div class="pills" style="margin-top:7px">${items.join('')}</div></div>`
 }).join('');
 return cols(pad(`<div class="between"><b>${main&&S.baseline?'От сборки '+S.baseline.build+' · ред. '+S.baseline.revision:('От '+H(short(dlt.previous)))} → ${H(short(dlt.current))}</b>${button('go','comparison','Выбрать пару','link')}</div>`+
    grid(stat('Было',dlt.previous_count),stat('Стало',dlt.current_count),stat('Подтверждены','+'+dlt.gained.length,'inkgood'),stat('Потеряны','−'+dlt.lost.length,'inkbad'))),
    `<div class="halves">${pad('<h2>Функции</h2>'+boxes([['gained','Подтверждены','good'],['lost','Потеряли подтверждение','danger'],['stable','Сохранились','blue'],['reproved','Новое основание','blue'],['added','Добавлены','warn'],['removed','Убраны','warn']]))}${pad('<h2>Требования</h2>'+boxes([['unchanged_issues','Повторный отказ','danger'],['fixed','Отказ устранён','good'],['broken','Были выполнены, теперь нарушены','danger'],['unverified','Лишились доказательства','warn'],['pending','По-прежнему открыты','warn']]))}</div>`)
}
function measureText(x){
 const [n,a,b]=x.measure;
 if(x.kind==='switch_skew'&&b!=null){
    if(!n)return 'Оценка выше предела на '+fmt(b)+' мА. Перегрузка не доказана';
    return a?'Ток выше предела на '+fmt(a)+' мА':'Нарушение в опыте'
 }
 if(x.kind==='switch_overload')return 'Нарушений '+fmt(n)+' · превышение до '+fmt(a)+' мА';
 if(x.kind==='screen'||x.kind==='startup')return 'Случаев '+fmt(n)+' · до '+fmt(a/1000)+' мс · всего '+fmt(b/1000)+' мс';
 if(x.kind==='deadline'||x.kind==='separation')return 'Не хватает '+fmt(n/1000)+' мс';
 if(x.kind==='transfer'||x.kind==='weld'||x.kind.startsWith('switch_'))return 'Нарушений '+fmt(n);
 if(x.kind.startsWith('dc_'))return 'Нарушений в сети '+fmt(n)+(a?' · отклонение '+fmt(a)+(['dc_overload','dc_contact_current'].includes(x.kind)?' мА':' мВ'):'');
 return x.measure.map(k=>fmt(k)).join(' · ')
}
function changedBasis(x){
 const u=x.effect;if(!u)return '';
 const detail=[];
 for(const [edge,[prev,next]] of Object.entries(u.paths))detail.push(H(edge)+' · '+H(prev??'нет')+' → '+H(next??'нет'));
 const quantities={coil_ma:['Катушка','мА'],off_ms:['Отпускание','мс'],on_ms:['Включение','мс']};
 for(const d of u.devices){
    const items=[];
    const show=k=>Array.isArray(k)?span(k):fmt(k);
    for(const [k,[a,b]] of Object.entries(d.values)){
       if(quantities[k]&&a!=null&&b!=null){
         const [label,unit]=quantities[k];items.push(label+' '+show(a)+' → '+show(b)+' '+unit)
       }else if(k==='time_basis'&&a&&b)items.push('Время · '+(a==='upper'?'верхний предел':'точка')+' → '+(b==='upper'?'верхний предел':'точка'));
       else if(k==='uses'&&a&&b)items.push('Переназначены группы');
       else if(k==='ratings'&&a&&b)items.push('Пределы исполнения')
    }
    const cards=d.old===d.new?H(d.old):H(d.old??'нет')+' → '+H(d.new??'нет');
    detail.push('<b>'+H(d.relay)+'</b> · '+cards+(items.length?'<br>'+items.join(' · '):''))
 }
 if(!detail.length&&u.topology)detail.push('Другой путь через контакты');
 return detail.length?`<details><summary>Что меняется · ${detail.length}</summary><div class="sub">${detail.map(y=>'<p>'+y+'</p>').join('')}</div></details>`:''
}
function attemptsView(){
 const p=S.policy||{observations:[],stopped:[]};
 const o=p.observations.map(x=>tr([jumpPrior(x.case,x.inputs),H(causeName(x.label)),measureText(x),x.streak,
   x.improved?badge('Улучшен','good'):x.streak>1?badge('Сменить принцип','danger'):badge('Первое наблюдение','blue')])).join('');
 const stops=p.stopped.map(x=>{
   const tested=x.reason==='two_failures'?x.attempts:[x.previous];
   const links=tested.map(id=>jumpPrior(id,id===x.previous?x.previous_key:p.observations.find(y=>y.case===id&&y.label===x.label)?.inputs)).join(' → ');
   return tr([button('jump',x.case,short(x.case),'link'),H(causeName(x.label)),H(why[x.reason]),links],null,null,x.case===v)
 }).join('');
 const main=card(strip('<h2>Пропущены до симуляции</h2>')+table(['Ветвь','Отказ','Причина','Основание'],stops||tr(['—','Нет повторов','',''])))+
 card(strip('<h2>Наблюдения по причинам отказов</h2>')+table(['Ветвь','Отказ','Измерено','Серия','Решение'],o||tr(['—','Нет записей','','',''])));
 const check=q?.decision?.checks||[];
 const actions={timing:'Изменились задержки',replace_principle:'Другой принцип',hardware:'Изменился состав',reuse:'Результат сохранён'};
 const side=pad(`<h2>${H(short(v))} · допуск к повтору</h2>`+(q&&!check.length?attemptNote(q):'')+
 check.map(x=>`<div class="note">${badge(actions[x.action]||x.action,'blue')}<br>${H(causeName(x.label))} · ${jumpPrior(x.previous,x.previous_key)}${changedBasis(x)}</div>`).join('')+
 `<hr><small>Совпадение причины останавливает повтор. После двух попыток без улучшения нужен другой принцип. Пропуск ветви не доказывает невозможность решения.</small>`);
 const two=p.stopped.filter(x=>x.reason==='two_failures').length;
 const score=grid(stat('Наблюдений',p.observations.length),stat('Без изменения причины',p.stopped.length-two),
   stat('После двух неудач',two),stat('Всего пропущено',p.stopped.length));
 return split(cols(score,main),side)
}
function progressView(){
 title('Доказательства по функциям',q?short(v)+' · '+names[q.state]:'Текущая сборка',
       tabs('checkPage',{functions:'Функции',gate:'До перебора',attempts:'Повторы',delta:'Изменения'},checkPage));
 return ({gate:gateView,functions:functionView,attempts:attemptsView,delta:changesView})[checkPage]()
}
