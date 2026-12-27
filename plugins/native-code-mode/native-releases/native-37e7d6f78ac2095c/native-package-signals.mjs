// Bounded, non-executable features for previously unknown packages. Descriptions,
// code and untrusted tokens never leave this module. No installer or interpreter.
const dictionary=new Map();
for(const row of [
  'wiring проводка проводки разводка разводки', 'cable кабель кабелю кабелям кабельный кабельной кабельного кабеля кабелей кабельных',
  'panel cabinet enclosure switchboard щит щита щитов шкаф шкафа шкафов', 'load нагрузка нагрузки нагрузку', 'fill заполнение заполнения заполненность',
  'tray лоток лотка лотков лотке', 'reserve запас запаса резерв резерва остаток остатка', 'capacity вместимость емкость емкости',
  'sensor gauge датчик датчиков датчика датчику датчиком', 'thermal temperature тепловой тепловых теплового температура температуры температурного температурных температурный',
  'connector разъем разъема разъемов', 'terminal клемм клемма клеммных клеммник клеммника клеммы',
  'voltage напряжение напряжения', 'circuit контур контура цепи цепь', 'transformer трансформатор трансформатора трансформаторов',
  'schedule график расписание', 'power мощность мощности питания', 'pressure давление давления',
  'drawing чертеж чертежей чертежа', 'invoice счет счета счетов', 'estimate смета смету сметы смет',
  'quantity количество количества', 'procurement закупка закупок закупки закупкам закупку закупках purchasing', 'inventory запасы остатки инвентаризация',
  'forecast forecasts forecasting прогноз прогнозы прогноза прогнозу прогнозом прогнозирование прогнозирования прогнозировать спрогнозировать', 'conversion преобразование преобразовать конвертация конвертировать',
  'calibration калибровка калибровки калибровку', 'weights вес масса массы весов',
  'barcode штрихкод штрихкоды штрихкодов', 'coordinates координаты координат',
  'coordinates координатах', 'address адреса адрес адресов', 'geocoding геокодирование геокодирования',
  'archive архив архива архивов', 'table таблица таблицу таблицы таблиц таблице', 'document документ документа документов',
  'image изображение картинка изображения изображений', 'audio аудио звук', 'video видео',
  'watermark водяной watermarking', 'vector вектор векторный векторных', 'color цвет цвета цветов',
  'geometry геометрия геометрии', 'polygon многоугольник полигон полигона','statistics статистика статистику статистики',
  'encoding кодировка кодировку кодировки', 'simulation моделирование моделирования',
  'measurement измерения измерений измерение', 'distance расстояние расстояния', 'units единицы единиц',
  'battery аккумулятор аккумулятора батарея батареи батарей', 'copper медь меди медного',
]){
  const seq=row.split(' ');
  for(const s of seq)dictionary.set(s,seq[0]);
}
const stop=new Set(('auto cli tools tool package library example python node bun javascript typescript powershell '+
 'import script scriptpath execute install run function export file files read write parse print code package packages data text '+
 'пакет пакета файлов файл файла чтение читать вывод установить модули модуль анализ анализа скрипт библиотека библиотеку '+
 'разобрать получить вычислить проверить выбрать показать посчитать запустить найти данных командлет поддержка версия '+
 'from with this your that using into provides support used more high based simple fast new other without').split(' '));
function tokens(text){
  const result=new Set();
  if(typeof text!=='string')return result;
  const words=text.slice(0,1200).replace(/([a-z])([A-Z0-9])/g,'$1 $2').normalize('NFKC').toLowerCase().replaceAll('ё','е').match(/[a-zа-я][a-zа-я0-9]*/gu)||[];
  for(const word of words){
    if(word.length>48||word.length<3||stop.has(word))continue;
    const part=dictionary.get(word)??word;
    result.add(part);
    if(result.size===64)break;
  }
  return result;
}
export const querySignals=tokens;
export function signals(tags,description){
  const keys=Array.isArray(tags)?tags.slice(0,32).filter(k=>typeof k==='string').join(' '):tags;
  return {tags:tokens(keys),description:tokens(description)};
}
export function measureSignals(task,features){
  if(!features||task.disable||!task.signals.size)return -1;
  const {tags,description}=features;
  if(task.essential&&!tags.has(task.essential)&&!description.has(task.essential))return -1;
  let explicit=0,implicit=0,unique=false;
  for(const s of task.signals){
    if(tags.has(s)){
      explicit++;
      if(s.length>=5&&(!task.multi||s===task.essential))unique=true;
    }else if(description.has(s))implicit++;
  }
  if(!unique&&explicit+implicit<2)return -1;
  // New providers are candidates for inspection. Trusted, specific matches
  // outweigh descriptions, even when the description repeats a keyword.
  return 380+Math.min(360,explicit*90+implicit*45);
}
export function moduleSignals(content){
  // Literal manifest fields only. Do not evaluate PS data files, scripts, or values.
  const read=key=>new RegExp('(?:^|[;{\\n])\\s*'+key+'\\s*=\\s*(?:@?\\(([^()\\r\\n]{1,768})\\)|(["\\x27])([^$\\r\\n]{1,768}?)\\2)','i').exec(content);
  const literal=k=>{
    const m=read(k);
    if(!m)return '';
    if(m[3])return m[3];
    return /^(?:\s*['"][\p{L}0-9_. -]+['"]\s*,?)+$/u.test(m[1])?m[1]:'';
  };
  return signals([literal('Tags'),literal('FunctionsToExport'),literal('CmdletsToExport')],literal('Description'));
}
export function pythonSignals(content,name,version){
  const body=content.slice(0,16384).split(/\r?\n\r?\n/,1)[0];
  const fields=new Map();
  for(const line of body.split(/\r?\n/)){
    const m=/^(Name|Version|Keywords|Summary):[ \t]*(.*)$/i.exec(line);
    if(m)fields.set(m[1].toLowerCase(),m[2].trim());
  }
  if(fields.get('name')?.toLowerCase().replace(/[-_.]+/g,'-')!==name||fields.get('version')!==version)return;
  return signals(fields.get('keywords'),fields.get('summary'));
}
