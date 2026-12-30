/* Shared by panel and small-circuit viewers. Use the same names in both. */
const cadFamilies={
   electrical:'Электротехника',railway:'Железная дорога',pipeline:'Трубопроводы',valves:'Арматура',
   conductors:'Проводники',motion:'Механика и приводы',signals:'Род тока и сигналы',printing:'Печать',
   machines:'Электрические машины',transformers:'Трансформаторы',telephone:'Телефонная коммутация',
   collectors:'Токосъёмники',protection:'Защита',passive:'Пассивные элементы',instruments:'Измерения',
   semiconductors:'Полупроводники',vacuum:'Электровакуумные приборы',lighting:'Освещение',detectors:'Детекторы',
   waveguide:'Волноводы',antennas:'Антенны',delay:'Линии задержки',communication:'Связь',
   phones:'Телефоны',exchange:'Телефонные станции',telegraph:'Телеграф',acoustics:'Акустика',
   digital:'Цифровая техника',heating:'Электронагрев',quantum:'Квантовые приборы',dimensions:'Размеры',
   telemetry:'Телеметрия',switching:'Коммутация',coils:'Катушки',fields:'Поля',annunciation:'Сигнализация',
   analog:'Аналоговая техника',optics:'Оптика',frequency:'Частота',pcm:'Импульсное кодирование',
   displays:'Индикаторы',storage:'Запоминающие устройства',tdm:'Временное разделение',
   relays:'Релейная защита',sources:'Источники'
 };
const cadClasses={
    ALARM:'Оповещатель',APPLICATION:'Исполнение',ARCHIVE:'Доп. карточка',AUX:'Принадлежность',AUX_CONTACT:'Блок-контакт',
    BASE:'Основание',BATTERY_MODULE:'Модуль АКБ',BREAKER:'Автомат',BUFFER:'Буфер питания',BUS_CONNECTOR_SET:'Комплект шин',
    BUZZER:'Зуммер',B_ITEM:'Изделие',B_INTERFACE:'Граница',CLAMP:'Зажим',CONNECTOR:'Соединитель',CONTACTOR:'Контактор',
    CONVERTER:'Преобразователь',COUPLER:'Переходник',CT:'Трансформатор тока',DC_UPS:'ИБП постоянного тока',
    DIODE:'Диод',DISCONNECTOR:'Разъединитель',DISTRIBUTION:'Распределение',DISTRIBUTOR:'Распределительный блок',
    ECB:'Электронная защита',FERRULE:'Наконечник',FUSE:'Предохранитель',FUSE_HOLDER:'Держатель вставки',FUSE_KIT:'Комплект защиты',
    GUIDED:'Реле с принудит. связью',GUIDED_RELAY:'Реле с принудит. связью',IMD:'Контроль изоляции',INDICATOR:'Индикатор',
    INRUSH:'Ограничитель тока',INSERT:'Плавкая вставка',INSULATION_MONITOR:'Контроль изоляции',INTERFACE_RELAY:'Интерфейсное реле',
    LAMP:'Лампа',LED:'Светодиод',MCB:'Модульный автомат',MCCB:'Автомат в литом корпусе',MEASURE:'Контроль сети',
    MECH:'Механизм',METER:'Измеритель',MONITOR:'Реле контроля',MOTOR:'Электропривод',OPERATOR:'Орган управления',
    ORING:'Развязка питания',PHASE_MONITOR:'Контроль фаз',PSU:'Блок питания',RCCB:'ВДТ',RCD:'Диф. защита',REDUNDANCY:'Резервирование',
    RELAY:'Реле',RELAY_KIT:'Комплект реле',RELAY_SOCKET:'Колодка реле',RESIDUAL_BLOCK:'Дифференциальный блок',
    RESISTOR:'Резистор',RETAINER:'Фиксатор',SAFETY:'Безопасность',SAFETY_RELAY:'Реле безопасности',SELECTOR:'Переключатель',
    SOCKET:'Розетка',SSR:'Твердотельное реле',SUPPLY:'Источник питания',SUPPRESSION_MODULE:'Подавление выбросов',
    SYNC:'Синхронизм',SYNCHRONISM_MONITOR:'Контроль синхронизма',TEMP:'Датчик температуры',TERMINAL:'Клемма',
    TIMER:'Реле времени',TIMER_ACCESSORY:'Модуль времени',TRANSDUCER:'Преобразователь',TRANSFER:'Переключение питания',
    TRANSFORMER:'Трансформатор',TRIP:'Расцепитель',UVR:'Минимальное напряжение',VOLTAGE:'Контроль напряжения'
   };

/* The browser owns keyboard navigation, the selected value and change events.
   Older engines keep a plain select with exactly the same values. */
function cadPicker(menu,resolve,paint,describe=null){
 if(!menu||menu.multiple||menu.size>1||!window.CSS?.supports('appearance','base-select')||
     !('HTMLSelectedContentElement' in window))return;
 const opts=Array.from(menu.options);
 if(!opts.length||menu.querySelector(':scope>button')&&opts.every(o=>o.querySelector('.cadCaption')))return;
 const picked=menu.selectedIndex,cache=new Map();
 let button=menu.querySelector(':scope>button');
 if(!button){
   button=document.createElement('button');button.type='button';button.tabIndex=-1;
   button.innerHTML='<selectedcontent></selectedcontent>';
 }
 for(const opt of opts){
   const code=opt.value,caption=opt.querySelector('.cadCaption')?.textContent??opt.getAttribute('label')??opt.textContent;
   if(!opt.hasAttribute('value'))opt.value=code;
   const sign=resolve(code,caption);
   if(!cache.has(sign)){
     const el=document.createElement('span');
     el.innerHTML=paint(sign,code)||cadMarks.icon('list');
     cache.set(sign,el.firstElementChild)
   }
   const label=document.createElement('span');label.className='cadCaption';label.textContent=caption;
   const extra=describe?.(code);
   const full=extra?caption+' · '+extra:caption;
   if(!opt.title||extra)opt.title=full;
   opt.setAttribute('aria-label',full);opt.removeAttribute('label');
   opt.replaceChildren(cache.get(sign).cloneNode(true),label)
 }
 if(!button.parentNode)menu.prepend(button);
 menu.selectedIndex=picked;menu.classList.add('cadPick')
}
