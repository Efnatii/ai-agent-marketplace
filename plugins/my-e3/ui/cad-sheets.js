/* Column formatting is based on the header contract or explicit numeric
   marks supplied by the renderer. Never derive an electrical state from text. */
const cadSheets=(()=>{
 const {icon}=cadMarks;
 const headingMarks={
   'Функция':'formula','Формула':'formula','Реализация':'model','Функций':'formula','Условие':'trial','Условия':'trial','Выход':'out','Уровни':'mixed',
   'Контакты':'open','Группы':'pole','Проводимость':'rail','Стыки':'link','В модели':'trial','Проверить исполнение':'flags',
   'Сигнал':'signal','Состояние':'mixed','З':'open','Р':'closed','Перекл.':'transferPair','Цепь':'rail','Получатель':'in','Вход':'in','Передатчик':'out',
   'Назначение и условие':'formula','Модуль':'model','Направление':'right','Принимает':'in','Выдаёт':'out','Отклик':'feedback',
   'Таймер':'timer','Фронт, мс':'trigger','Спад, мс':'reset','Задание':'timer','Длительность':'width','Время, мс':'fresh',
   'Точки':'crosshair','До границы, мс':'bounds','Уставка':'bounds','Событие':'trigger','Пауза, мс':'width','Длительность, мс':'width',
   'Пуски':'trigger','Отмен':'reset','Вне окна':'alarm','Отменено':'reset','Завершено':'check','Выбран':'check','Тест':'trial',
   'Ожидается':'base','Результат':'trial','Граница':'bounds','Канал':'rail','Появились':'trigger','Сняты':'reset','Переход':'mixed',
   'Сеть':'ac','Шина':'bus','Сеть I':'ac','Сеть II':'ac','Ввод':'bus','Питание':'source','Цепи без питания':'missingPath','Появилось питание':'source',
   'Измерительный канал':'monitor','Величина':'monitor','До размыкания':'pole','После ВА':'breaker','После КМ':'contactor','После':'open',
   'Связь с PE':'protective','Проверено до PE':'protective','Катушки':'coil','Полюса':'pole','От секции':'bus','Ток, А':'amp','Заряд, А':'dc',
   'Пик, Вт':'watt','Напряжение':'volt','Напряжение, В':'volt','Расчёт, В':'volt','Частота, Гц':'frequency','Порог, мА':'rcd_sensor','Порог, кОм':'resistance',
   'Под напряжением, с':'timer','До преобразования':'ac','Остаток, А·ч':'storedPower','ЗУ':'dc','Источник':'source','Под питанием':'source',
   'Сценарий':'wave','Опыт':'trial','Режим':'switch','Проверка':'proof','Отказ':'alarm','Тип':'stack','Аппарат':'panel','Ветвь':'split',
   'Статус':'trial','Наблюдение':'monitor','Путь':'split','Проверки':'trial','Нарушений':'alarm','Совпало':'check','Фаза':'phases',
   'Проход':'tree','Изменение':'diff','Вариант':'diff','Состав':'stack','Корпуса':'panel','Выводы':'terminal','Основание':'sheet','Обозначение':'panel',
   'Выбрано':'check','Итог':'proof','Причина':'flags','Наблюдений':'monitor','Критерий':'proof','Требование':'sheet','Содержание':'sheet','Ошибок':'fail','Открыто':'gap',
   'Нижний аппарат':'breaker','Уставка, А':'amp','Сверху':'high','Снизу':'low','Рабочий, мА':'amp','С пуском, мА':'limitInrush','Выдержка':'timer',
   'Условие проверки':'proof','Ограничивает':'bounds','Ограничение':'bounds','Запас, мс':'width','Объект':'crosshair','Смежник':'ext',
   'Связь':'link','Стоп':'button','Запас':'bounds','Допуск I':'in','Допуск II':'in','Кто читает':'tap','Вход или источник':'in','Активно':'one','Цитата':'sheet','Действующий пункт':'sheet','Что проверить':'flags'
 };
 const panes={'Свойства':'list','Данные':'sheet','Связи':'link','Выводы':'terminal','Эпизоды':'wave','Испытания':'trial','Опыты':'trial',
    'Контакты':'open','Условия':'formula','Питание':'source','Формула':'formula','Проверки':'proof','Основания':'sheet','Цепь':'rail'};
 const has=(o,k)=>Object.hasOwn(o,k);
 const numeric=/^(?:[−+-]?\d[\d .,\u00a0\u202f]*(?:(?:\/|из)\s*\d[\d\s]*)?\s*(?:%|А|мА|мс|В|с)?|—|·)$/;
 function align(b){
   if(b.dataset.cadTable||!b.tHead||!b.tBodies.length)return;
   const hs=Array.from(b.tHead.rows[0]?.cells||[]),rows=Array.from(b.tBodies[0].rows).filter(row=>row.cells.length===hs.length);
   if(!hs.length)return;
   b.dataset.cadTable='1';
   const compact=b.closest('#detail,#details')||hs.length>=11;
   const words=hs.map(th=>th.textContent.trim());
   let count=0;
   hs.forEach((th,i)=>{
     const col=words[i],sample=rows.slice(0,7).map(row=>row.cells[i]);
     const graph=sample.some(td=>td.querySelector(':scope>.readMeter'));
     const amount=sample.some(td=>td.querySelector(':scope>.ampCell,:scope>.num:only-child'))||
       i>0&&sample.some(td=>/\d/.test(td.textContent))&&sample.every(td=>numeric.test(td.textContent.trim())&&!td.querySelector('.stateBit,.mono,button,.pill,.namedMark'));
     if(graph||amount){
       const cls=graph?'meterField':'numberField';th.classList.add(cls);rows.forEach(row=>row.cells[i].classList.add(cls))
     }
     const k=col==='Основание'&&words.includes('Шаг, мм')?'socketBase':has(headingMarks,col)?headingMarks[col]:null;
     if(!k||th.querySelector('svg')||compact&&i>1&&!(col==='З'||col==='Р'||col==='Перекл.'))return;
     // Keep text for units and action semantics. A symbol does not replace a rating.
     if(['З','Р','Перекл.'].includes(col)){
       const title=({'З':'Замыкающие','Р':'Размыкающие','Перекл.':'Переключающие'})[col];
       th.title=title;th.setAttribute('aria-label',title);th.innerHTML=icon(k);return
     }
     if((count<3||hs.length<6)&&!graph&&!amount&&!th.closest('.cmpHead')){
       th.insertAdjacentHTML('afterbegin',icon(k));count++
     }
   })
 }
 function style(root){
   for(const b of root.querySelectorAll('.wide>table,#details .scroll>table'))align(b);
   for(const p of root.querySelectorAll('.propertyTabs button[data-pane]')){
     if(p.querySelector('svg'))continue;
     const k=p.textContent.trim();if(has(panes,k))p.insertAdjacentHTML('afterbegin',icon(panes[k]))
   }
   for(const b of root.querySelectorAll('button.sourceRef:not(.cadLink)')){
     b.classList.add('cadLink');b.insertAdjacentHTML('afterbegin',icon('sheet'))
   }
   for(const r of root.querySelectorAll('.wide tr[data-a]'))if(!r.hasAttribute('tabindex')){
     r.tabIndex=0;
     r.addEventListener('keydown',ev=>{
       if(ev.target!==r)return;
       if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();r.click()}
       if(ev.key==='ArrowDown'||ev.key==='ArrowUp'){
         const sibling=ev.key==='ArrowDown'?r.nextElementSibling:r.previousElementSibling;
         if(sibling?.matches('tr[data-a]')){ev.preventDefault();sibling.focus()}
       }
     })
   }
 }
 return {style}
})();
