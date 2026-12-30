/* Catalogue illustrations, never a netlist or an assignment of terminals.
 * The article, title and any stated maker must agree. Only the fixed URLs
 * below can appear in catalogue links. Opening a data sheet is opt-in. */
const cadProducts=(()=>{
 const reference=new Map();
 const norm=s=>String(s??'').trim().replace(/\s+/g,' ').toUpperCase();
 const eaton=code=>'https://www.eaton.com/us/en-us/skuPage.'+code+'.html';
 const abb=code=>'https://empower.abb.com/ecatalog/ec/EN_NA/p/'+code;
 function register(article,maker,title,role,view,url,locator='Каталог',also='',properties={}){
   const samples=Array.isArray(view)?view:[],icon=typeof view==='string'?view:'';
   reference.set(norm(article),{article,maker,title,role,icon,samples,url,locator,also,...properties})
 }
 register('0311087','Phoenix Contact','URTK/S','Измерительная клемма с размыкателем','terminal',
   'https://www.phoenixcontact.com/en-us/products/test-disconnect-terminal-block-urtks-0311087');
 register('2800929','Phoenix Contact','CB 1/6-2/4 PT-BE','Основание для автомата','mounting',
   'https://www.phoenixcontact.com/en-nl/products/base-element-cb-1-6-2-4-pt-be-2800929');
 register('109910','Eaton','Eaton DILMP125(RDC24)','Контактор · 4 полюса',
   [['g755_contactor_no','Силовой контакт · 4 НО']],eaton('109910'));
 register('277946','Eaton','Eaton DILM150-XHI11','Блок контактов · 1 НО и 1 НЗ',
   [['g755_no','Замыкающий'],['g755_nc','Размыкающий']],eaton('277946'));
 register('CHCC1DU','Eaton','Bussmann CHCC1DU','Держатель вставки · 1 полюс','holder',eaton('CHCC1DU'));
 register('13091001','Socomec','Socomec ATyS d M','Блок контактов положения',
   [['g755_co','Положение I'],['g755_co','Положение 0'],['g755_co','Положение II']],
   'https://apac.socomec.com/en/reference/13091001','Каталог',
   'https://emea.socomec.com/sites/default/files/2026-02/ATyS-d-M---Remotely-Operated-Transfer-Sw_INSTALLATION-AND-OPERATING-MANUAL_2026-02-06-10-40-56_542929D_English_PLURI.pdf#page=19');
 register('93232010','Socomec','Socomec ATyS d M','Переключатель · 2 полюса',
   [['g755_co_neutral','Положения I – 0 – II']],'https://emea.socomec.com/en/reference/93232010');
 register('1SDA066317R1','ABB','1SDA066317R1','Независимый расцепитель',
   [['g721_move_manual13_dashed','Электромагнитный привод']],abb('1SDA066317R1'));
 register('1SDA068061R1','ABB','1SDA068061R1','Автомат · 4 полюса',
   [['breaker','Силовой контакт']],abb('1SDA068061R1'));
 register('1SVR730830R0400','ABB','ABB CM-ESS.2S','Реле контроля напряжения',
   [['g767_u11','Верхний предел'],['g767_u12','Нижний предел']],abb('1SVR730830R0400'));
 register('1SVR730885R3300','ABB','ABB CM-MPS.21S','Реле контроля фаз','phases',abb('1SVR730885R3300'));
 register('1SYD272115R0040','ABB','ABB SDB202/40','Выключатель-разъединитель · 2 полюса',
   [['g755_isolator','Разъединение']],'https://shop.in.abb.com/1syd272115r0040/sdb202-40-switch-disconnector-2p-40a.html');
 register('203351','Pepperl+Fuchs','KFD2-SR2-Ex1.W.LB','Разделительный усилитель','isolatedInput',
   'https://files.pepperl-fuchs.com/webcat/navi/productInfo/pds/203351_eng.pdf#page=1','Паспорт');
 register('2913020060-01','DEIF','DEIF HAS-111DG','Синхронизатор',
   [['g767_q_sync','Контроль синхронизма']],
   'https://www.deif.com/products/instruments-switchboard-accessories/synchronising-instruments/has-111dg-synchronisation-circuit-breaker-closing/','Серия HAS-111DG');
 register('66.82.9.024.4000','Finder','Finder 66.82','Силовое реле',
   [['coil','Катушка реле']],'https://cdn.findernet.com/app/uploads/S66EN.pdf','Серия 66');
 register('83.02.0.240.0000','Finder','Finder 83.02','Многофункциональное реле времени','timer',
   'https://cdn.findernet.com/app/uploads/IB8302EN.pdf#page=1','Руководство 83.02');
 register('B71037000W','Bender','Bender isoRW425-D4W-4','Контроль изоляции',[['g767_impedance28','Сопротивление изоляции']],
   'https://www.bender.de/fileadmin/content/Products/m/d/isoRW425_D00052_M_XXDE.pdf#page=44','Руководство, с. 44');
 register('J2405-02-11','A.M.I.','A.M.I. J2405','Сигнальное табло','annunciator',
   'https://www.ami-control.com/notices/Indicator_Range_EN01_01_06_2018.pdf#page=4','Серия J2405');
 register('METSEPM5560','Schneider Electric','Schneider Electric PM5560','Измеритель параметров сети',
   [['meter','Измерение']],'https://www.se.com/uk/en/product/METSEPM5560/pm5560-meter-2-ethernet-up-to-63th-h-11m-4di-2do-52-alarms/');
 register('PYF-14-PU','Omron','Omron PYF-14-PU','Колодка реле','socketBase',
   'https://www.ia.omron.com/products/family/3506/lineup.html');
 register('S222296','ZIEHL','ZIEHL UFR1001E','Контроль напряжения и частоты',
   [['g767_u11','Повышение U'],['g767_u12','Понижение U'],['g767_frequency1','Частота']],
   'https://www.ziehl.com/en/UFR1001E');
 register('G1062721','Mersen','Mersen CUS101','Держатель вставки · 1 полюс','holder',
   'https://us.mersen.com/en/products/modulostar-cus10/g1062721-cus101');
 register('A1062715','Mersen','Mersen CUS103','Держатель вставки · 3 полюса','holder',
   'https://us.mersen.com/en/products/modulostar-cus10/a1062715-cus103');
 // For known series, product-level forms only fill a gap in the display.
 // They must never extend the current list of assigned groups or pins.
 register('309091','КЭАЗ','OptiDin BM63-МССК 2-ОМ4','Модуль контактов',
   [['g755_co','Переключающий × 2']],'https://keaz.ru/catalog/product/309091','Каталог',
   'https://files.keaz.ru/f/8801/katalog-tm-keaz-optima.pdf#page=30',
   {kind:'AUX_CONTACT',alsoName:'Группы, с. 30',check:p=>p.length<6?'Две группы в каталоге. Не все выводы указаны в карточке.':''});
 register('93232006','Socomec','ATyS d M 2P 63 A','Переключатель · 2 полюса',
   [['g755_co_neutral','Положения I – 0 – II']],'https://apac.socomec.com/en/reference/93232006','Каталог','',{kind:'TRANSFER'});
 register('PNOZ s4.1 750154','Pilz','PNOZ s4.1','Реле безопасности',
   [['g755_no','Замыкающий × 3'],['g755_nc','Размыкающий × 1']],
   'https://www.pilz.com/en-IT/eshop/product/750154','Каталог','',
   {kind:'SAFETY',extra:'Один полупроводниковый выход',check:p=>p.length<8?'В карточке нет полного списка выводов.':''});
 register('7S.16.9.024.5510','Finder','Finder 7S.16, 5 НО и 1 НЗ с принудительной связью','Реле с принудительной связью',
   [['g756_coil','Катушка'],['g755_no','Замыкающий × 5'],['g755_nc','Размыкающий × 1']],
   'https://cdn.findernet.com/app/uploads/S7SEN.pdf#page=3','Серия 7S','',{kind:'GUIDED'});
 register('55.34.8.240.0000 + 94.P4 + 094.71','Finder','55.34 AC + 94.P4 + 094.71','Реле с колодкой',
   [['g756_coil','Катушка'],['g755_co','Переключающий × 4']],
   'https://cdn.findernet.com/app/uploads/S55EN.pdf#page=4','Серия 55',
   'https://cdn.findernet.com/app/uploads/S55EN.pdf#page=9',{kind:'RELAY_KIT',alsoName:'Колодка, с. 9'});
 register('1SFL527102R1111','ABB','AF205-40-11-11','Контактор · 4 полюса',
   [['g755_contactor_no','Силовой НО × 4'],['g755_no','Вспомогательный НО'],['g755_nc','Вспомогательный НЗ']],
   'https://library.e.abb.com/public/cf7df2c0a50194c9c1257e360035da8a/Block%20Contactors%209AKK106354A1393.pdf#page=31',
   'Серия AF, с. 31','',{kind:'CONTACTOR',check:p=>p.length<14?'В каталоге также 1 НО и 1 НЗ. Проверьте состав выводов.':''});
 function get(q){
   if(!q)return;
   const p=reference.get(norm(q.article));
   if(!p||norm(p.title)!==norm(q.title))return;
   if(p.kind?(q.kind!==p.kind||norm(q.maker)!==norm(p.maker)):
      (!['B_ITEM','ARCHIVE','APPLICATION'].includes(q.kind)||norm(q.maker)&&norm(q.maker)!==norm(p.maker)))return;
   return p
 }
 function links(product,escape){
   if(!product||reference.get(norm(product.article))!==product)return '';
   const link=(url,text)=>'<a target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" href="'+
     escape(url)+'">'+escape(text)+' ↗</a>';
   return '<div class="catalogRefs" data-product="'+escape(product.article)+'">'+
     link(product.url,product.maker+' · '+product.locator)+
     (product.also?link(product.also,product.alsoName||'Контакты, с. 19'):'')+'</div>'
 }
 return {get,links}
})();
