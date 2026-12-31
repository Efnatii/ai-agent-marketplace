// The marks describe how a view is populated, never who last edited a record.
// The same file is included in both read-only viewers.
const TabOrigin=(()=>{
 const labels={
  input:['Вы или агент','Вы или агент задаёте исходные данные проекта.'],
  auto:['Авто','MY E3 строит схему, рассчитывает значения или проверяет результат.'],
  source:['Источник','Данные из документа, справочника или решения владельца.']
 };
 const input=note=>['input',note],auto=note=>['auto',note],source=note=>['source',note];
 const mixed=(given,result)=>['input auto','Вы или агент задаёте '+given+'. MY E3 '+result+'.'];
 const checked=(what,result)=>['source auto',what+'. MY E3 '+result+'.'];
 const board={
  control:auto('Компилятор строит цепи и назначает контакты. Состояние берётся из кадра модели.'),
  power:mixed('силовые назначения и параметры ветвей','строит сеть и распределяет фазы с признаком AUTO'),
  flow:mixed('условия включения и отмены','находит входы и получателей команды'),
  progress:mixed('назначение и формулу функции','проверяет уровни, цепь и отклик'),
  logic:mixed('формулы и входные сигналы','сверяет их с наблюдениями и цепями'),
  'parts:bodies':auto('Компилятор распределяет группы по аппаратам и подбирает исполнения.'),
  'parts:terminals':auto('Компилятор назначает контактные группы, выводы и участки цепи.'),
  inputs:mixed('внешние сигналы и их назначение','проверяет, кто использует сигнал'),
  'parts:stock':source('Карточки из подключённой библиотеки оборудования.'),
  'parts:symbols':source('Готовые обозначения из фонда УГО.'),
  'parts:resources':input('Вы или агент задаёте допустимое оборудование и ограничения для модулей.'),
  state:auto('Состояния сигналов и переходы получены при моделировании.'),
  trace:auto('Модель воспроизводит события и записывает отклик по времени.'),
  schedule:auto('MY E3 вычисляет интервалы и сравнивает их с условиями испытаний.'),
  clock:auto('MY E3 сопоставляет выдержки и измеренные интервалы.'),
  memory:auto('MY E3 строит узлы памяти и прослеживает их работу в сценариях.'),
  joins:auto('MY E3 находит зависимости и проверяет совместные состояния сигналов.'),
  ownership:auto('MY E3 определяет общие аппараты и последствия их отказов.'),
  current:auto('MY E3 рассчитывает токи и запас по режимам.'),
  availability:auto('MY E3 прослеживает питание и общие точки отказа.'),
  inrush:auto('MY E3 рассчитывает токи при пуске и работе.'),
  operation:auto('MY E3 сравнивает допустимые режимы нагрузки.'),
  protect:auto('MY E3 проверяет защиту и непрерывность цепей.'),
  physical:mixed('номиналы, уставки и ограничения','проверяет совместимость и запас'),
  pickup:mixed('измеряемые величины и пороги','проверяет каналы и обратную связь'),
  battery:auto('MY E3 рассчитывает запас энергии и восстановление заряда.'),
  'parts:power':auto('MY E3 суммирует токи катушек по шинам питания.'),
  branch:auto('Компилятор сохраняет варианты и причины выбора или отказа.'),
  study:mixed('изменения для сравнения','сопоставляет сборки и результаты проверок'),
  decision:auto('MY E3 выбирает реализацию из доступных вариантов.'),
  balance:auto('MY E3 распределяет нагрузку и проверяет токи по фазам.'),
  'catalogue:matrix':checked('Критерии из исходного перечня','сопоставляет их с результатами проверок'),
  'catalogue:basis':checked('Формулировки из реестра требований','показывает сверку и связи с проверками'),
  'catalogue:tests':mixed('ожидаемое действие и привязку к требованию','сравнивает их с наблюдениями'),
  sources:checked('Текст из реестра и перечня критериев','проверяет связи с функциями'),
  findings:auto('MY E3 выделяет расхождения и недостающие данные.'),
  journal:input('Вы или агент вносите решение и указываете основание изменения.'),
  alarms:auto('MY E3 собирает открытые ограничения и результаты проверок.')
 };
 const modes={
  'logic/cross':auto('MY E3 определяет связи между модулями и подсчитывает сочетания входов.'),
  'logic/cells':auto('Компилятор выбирает реализацию памяти и проверяет выдержки.'),
  'logic/proof':mixed('свойства схемы','проверяет их на модели'),
  'progress/release':auto('MY E3 разделяет результаты сценариев, проводимость и приёмку оборудования.'),
  'progress/chainDelta':auto('Сравнение с предыдущей сохранённой сборкой.'),
  'progress/priority':auto('Количество функций с общим препятствием по графу зависимостей.'),
  'journal/objectives':auto('Критерий задаёт автор. Компилятор проверяет сохранённый отказ.'),
  'journal/effort':auto('Время отдельных операций и их объединения без двойного счёта.'),
  'progress/support':auto('MY E3 прослеживает цепь от входа до выхода.'),
  'progress/response':auto('Модель сравнивает отклик при изменении одного входа.'),
  'progress/terms':auto('Компилятор показывает, в какие ветви вошло условие.'),
  'progress/storage':auto('MY E3 сравнивает состояния и предшествующие события.'),
  'progress/pairs':auto('MY E3 находит различия при одинаковых входах.'),
  'inputs/withdrawal':auto('Модель проверяет, что произойдёт без чтения входа.'),
  'sources/tasks':source('Условия приёмки и ответственные из перечня оснований.'),
  'sources/evidence':auto('MY E3 сводит результаты проверок по направлениям.'),
  'sources/parents':input('Вы или агент задаёте состав модулей, связи с редакциями и параметры поиска.'),
  'journal/reviews':source('Согласования фиксирует владелец проекта.'),
  'journal/grounds':auto('Повторные упоминания одного требования объединены.'),
  'journal/paths':auto('Изменения входов прослежены до зависимых условий. Общие испытания указаны отдельно.'),
  'journal/fields':auto('Сопоставлены значения в начале и конце выбранного периода.'),
  'journal/receipts':source('Протоколы испытаний вводит владелец проекта.'),
  'journal/modules':input('Вы или агент задаёте состав модулей и параметры поиска.'),
  'physical/curves':auto('MY E3 сравнивает ступени защит и отмечает недостающие данные.'),
  'physical/feeders':auto('MY E3 проверяет вводы и стойкость при коротком замыкании.'),
  'physical/ac':auto('MY E3 сопоставляет напряжения с рабочими диапазонами.'),
  'pickup/motion':auto('Модель сопоставляет команду с реакцией аппарата.')
 };
 const small={
  circuit:auto('Компилятор строит схему по формулам и выбранному набору аппаратов.'),
  apparatus:mixed('функции оборудования','показывает состояния и работу модели'),
  symbols:checked('Обозначения из фонда УГО','подсчитывает их применение в варианте'),
  terminals:auto('Компилятор назначает выводы.'),
  contacts:auto('Компилятор распределяет группы реле.'),
  links:auto('MY E3 находит стыки по схеме.'),
  logic:mixed('логические выражения','строит матрицу зависимостей'),
  library:checked('Библиотека исполнений реле','показывает, какие исполнения выбраны'),
  assigned:mixed('критерии подбора оборудования','проверяет назначенные исполнения'),
  parts:board['parts:stock'],glyphs:board['parts:symbols'],
  kits:source('Комплекты из библиотеки оборудования.'),
  pick:checked('Характеристики из карточек оборудования','сравнивает их с условиями отбора'),
  wiring:source('Выводы из подключённой библиотеки.'),
  feeders:source('Сведения об отходящих линиях из библиотеки.'),
  screening:source('Готовые варианты питания из библиотеки.'),
  checks:source('Ограничения из справочных данных.'),
  audit:source('Разборы условных обозначений из библиотеки.'),
  states:board.state,transfer:board.state,scope:board.trace,time:board.schedule,
  windows:board.schedule,reserve:auto('MY E3 определяет запас относительно заданных границ.'),
  faults:board.ownership,power:board.current,pulse:auto('Модель рассчитывает изменение тока и напряжения при пуске.'),
  channels:board.operation,margins:auto('MY E3 сравнивает параметры с допустимыми пределами.'),
  sensor:mixed('пороги и гистерезис','проверяет переключение датчика'),
  search:board.branch,trade:board.decision,outcomes:auto('MY E3 сохраняет причины отсева.'),
  reasons:auto('MY E3 сравнивает результаты повторных попыток.'),
  comparison:auto('MY E3 сравнивает рассчитанные варианты.'),
  replacement:auto('MY E3 сопоставляет выбранные реле.'),
  overview:auto('MY E3 сводит результаты сборки.'),
  ledger:mixed('требования и условия проверки','связывает требования с результатами'),
  coverage:auto('MY E3 определяет, какие требования и функции проверены.'),
  impact:auto('MY E3 определяет влияние входов на выходы.'),
  review:auto('MY E3 показывает ход испытаний и их итоги.'),
  trace:auto('MY E3 ведёт историю сборок и изменений.')
 };
 function panel(key,mode,context){
  if(context.reduced&&key==='logic')return input('Вы или агент задаёте формулы и их основания.');
  if(context.reduced&&key==='sources')return source('Исходные записи требований и критериев.');
  if(key==='catalogue:tests'&&!context.contractResults)return input('Условия испытаний заданы в проекте. Результатов пока нет.');
  if(context.draft){
   if(key==='flow')return input('Вы или агент задаёте входы, условия и команды.');
   if(['catalogue:matrix','catalogue:basis'].includes(key))return source('Исходные записи до расчёта сборки.');
  }
  return modes[key+'/'+mode]||board[key]
 }
 const mark=keys=>'<span class="originMark" aria-hidden="true">'+keys.split(' ').map(k=>'<i class="origin-'+k+'"></i>').join('')+'</span>';
 const info=([keys,explain])=>{
  const text=keys.split(' ').map(k=>labels[k][0]).join(' + ')+' · '+explain;
  return {keys,text,mark:mark(keys)}
 };
 const legend=()=>'<div class="originKey" role="group" aria-label="Откуда данные">'+Object.entries(labels).map(([k,[name,title]])=>
   '<span title="'+title+'">'+mark(k)+name+'</span>').join('')+'</div>';
 return {panel:(key,m,ctx)=>info(panel(key,m,ctx)),compact:key=>info(small[key]),legend}
})();
