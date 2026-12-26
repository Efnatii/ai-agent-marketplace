// @exec: {"yield_time_ms": 60000}
// Одна ячейка. Сначала получить сумму в PowerShell. Затем менять только процент в Python.
// Для другой ведомости выберите новый идентификатор в id.
const id = "order01", rate = 10;
if (!/^[a-z][a-z0-9]{0,23}$/i.test(id) || !Number.isInteger(rate) || rate < 0 || rate > 100)
  throw Error("Нужны короткий идентификатор и целый процент от 0 до 100.");
const handle = "native.order." + id;
const key = "gross-" + id;
if (typeof tools.tool_search === "function")
  await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
const call = args => tools.mcp__native_js__js({...args,output_format:"raw"});
const state = load(handle) ?? {step:"read"};
const keep = () => store(handle,state);
const pending = () => text(JSON.stringify({step:state.step,job_id:state.job,state:"running"}));
async function finish(args) {
  // До получения окончательной квитанции разрешено только ожидание того же job_id.
  const wait = () => call({title:"Дождаться расчёта заказа",job_id:state.job,wait_ms:12000});
  let r = state.job ? await wait() : await call(args);
  for (let i=0; ; ++i) {
    const d = r.structuredContent;
    if (r.isError || !d || !["running","completed"].includes(d.state)) {
      text(JSON.stringify({step:state.step,job_id:d?.job_id??state.job,
        error:d?.stderr?.text || r.content?.[0]?.text || "Нет подтверждения завершения"}));
      return;
    }
    if (!d.job_id || (state.job && state.job !== d.job_id))
      throw Error("Ответ относится к другой операции.");
    if (d.source_revision) {
      const previous=state.revision;
      if (previous && ["ref","version","lines"].some(k=>previous[k]!==d.source_revision[k]))
        throw Error("Версия кода изменилась при ожидании.");
      state.revision=d.source_revision;
    }
    state.job=d.job_id;
    keep();
    if (d.state==="completed") {
      if (d.exit_code!==0) throw Error("Операция не завершилась успешно.");
      return state.revision ? {...d,source_revision:state.revision} : d;
    }
    if (i===2) { pending(); return; }
    r=await wait();
  }
}
async function run() {
  if (state.step==="read") {
    const d=await finish({title:"Получить стоимость заказа",language:"powershell",
      code:"$NativeExport = [int](($NativeValues['prices'] | Measure-Object -Sum).Sum)",
      inputs:{prices:[100,150,250]}, save_as:key, if_version:0, yield_after_ms:2500});
    if (!d) return;
    const value=d.transfer?.saved;
    if (value?.name!==key || !Number.isSafeInteger(value.version) || value.version<=0)
      throw Error("Не удалось подтвердить сохранение суммы.");
    state.version=value.version;
    state.step="price";
    delete state.job;
    delete state.revision;
    keep();
  }
  if (state.step!=="price" || !Number.isSafeInteger(state.version) || state.version<1)
    throw Error("Проверьте состояние заказа.");
  if (state.job && state.rate!==rate)
    throw Error("Дождитесь прежнего расчёта со скидкой "+state.rate+"%.");
  state.rate=rate;
  const ref="price-"+id;
  const program=state.saved ? {edit:{action:"rerun",ref}} : {
    language:"python",code_ref:ref,
    code:"print(native_values[native_values['field']] * (100-native_values['rate']) // 100)"
  };
  const d=await finish({title:"Рассчитать сумму со скидкой",...program,inputs:{rate,field:key},
                         load_versions:{[key]:state.version},yield_after_ms:5000});
  if (!d) return;
  const loaded=d.transfer?.loaded?.[0], value=d.stdout?.text?.trim();
  if (loaded?.name!==key || loaded.version!==state.version || d.source_revision?.ref!==ref ||
      d.source_revision.version!==1 || !/^[0-9]+$/.test(value??""))
    throw Error("Не совпала версия данных, формула или тип результата.");
  state.saved=true;
  delete state.job;
  delete state.revision;
  keep();
  text(JSON.stringify({id,rate,amount:value,version:state.version,ref}));
}
await run();
