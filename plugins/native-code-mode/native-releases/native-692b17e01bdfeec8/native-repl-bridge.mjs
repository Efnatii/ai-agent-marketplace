// Compatibility for the native Windows drive-root permission serialization bug.
// Runs the stock Node REPL. Only narrows a drive-root write grant to its existing
// non-symlink children. All other policy fields and read/deny rules are preserved.
import fs from 'node:fs/promises';
import path from 'node:path';
import {codexHome,connectPrimary,markReady,startProfile} from './native-startup.mjs';
import { createInputRounds, inputContinuation, originalInput } from './native-node-input.mjs';
import { createValueStore } from './native-shared-values.mjs';
import readline from 'node:readline';
import { nativePresentation, wireNativeReply } from './native-repl-presentation.mjs';
import { requestCodeModeParent } from './native-code-mode-parent.mjs';
import { authority, executionTools, executionTitle, nativeExecution, rejectedExecution } from './native-execution.mjs';
const catalogReply=async(...args)=>(await import('./native-package-catalog.mjs')).catalogReply(...args);
import {activity} from './native-activity.mjs';
import { inlineJobOperation, inlineLanguageInvocation, normalizeNodeInvocation, transferFields, extraLanguages, guestLanguage } from './native-inline-routing.mjs';
import { prepareRevision } from './native-source-edits.mjs';
import {environmentRoot,prepareProjectCall,projectRoot,resolveProjectPython} from './native-project.mjs';
import { retainedOutput } from './native-retained-output.mjs';
import {createArchiveWriter} from './native-archive-writer.mjs';
import { attachReportView, attachRawView, beginExecutionView, isLegacyExecutionView, rawViewResource } from './native-raw-view.mjs';
import { nativeSettings } from './native-settings.mjs';
import { latestExecutionViews, latestWaveTool } from './native-latest-view.mjs';
import { usesNativeWidgets, localRuntimeInfo } from './agent-permissions.mjs';
import { IDLE_MS } from './native-language-sessions.mjs';

const {packages,desktop:{nativeExecutable,environment:nativeEnvironment,desktopPipe},assets:nodeKernelAssets,
  processes,acceptPacket,native,attach}=await connectPrimary();
const releaseDirectory = path.basename(import.meta.dirname);
const release = path.basename(path.dirname(import.meta.dirname)) === 'native-releases'
  && /^native-[a-z\d.-]+$/i.test(releaseDirectory) ? releaseDirectory : undefined;
const storageRoot=path.join(codexHome, 'code-mode', 'native-tmp');
const retained = retainedOutput(storageRoot, Date.now, {reuseMs:1500});
const settings = nativeSettings(codexHome, retained, release,
  (scope, thread, id, options) => execution.readSettledJob(scope, thread, id, options),
  (scope, id, exactScope) => execution.readJobStatus(scope, id, exactScope),
  (scope, ids, exactScope) => execution.watchJobs(scope, ids, exactScope));
const preferredFormat = () => settings.presentation().default_format;
// The language workers, supervisor and archive writer are not needed for MCP discovery.
const exchange=createValueStore();
const nodeLocalOptions=['session_id',...Object.keys(transferFields)];
let engine;
const runtime=()=>engine??=nativeExecution({
  exchange,
  configured: {
    js: nativeEnvironment.NODE_REPL_NODE_PATH ?? path.join(path.dirname(nativeExecutable), 'node.exe'),
    bun: packages?.bun ?? path.join(import.meta.dirname, 'bun.exe'),
    ...(packages && { python: packages.python }),
  },
  packages,
  retained,
  archiveWriter:createArchiveWriter(storageRoot,undefined,retained),
  previewLineCount: () => settings.presentation().preview_lines,
  preferredFormat,
});
const execution={
  tools:executionTools,
  cancelRequest:id=>engine?.cancelRequest(id),
  close:()=>engine?.close(),
  ...Object.fromEntries(['readSettledJob','readJobStatus','watchJobs','readJobCard','handles','captureStream','call','inspectEnvironment','readSourceFile','writeSourceFile','discoverPrimary']
    .map(method=>[method,(...args)=>runtime()[method](...args)])),
};
// Preserve the batched reader on the lazy facade as well as the single reader.
execution.inspectEnvironment.batch=(...args)=>runtime().inspectEnvironment.batch(...args);
const addedNames = new Set(['python', 'powershell', 'bun', 'exec_wait', 'exec_job', 'exec_output', 'exec_session_reset']);

const audit = path.join(codexHome, 'audits/2026-11-07-code-mode-workflow');
if (desktopPipe) {
  try {
    await fs.mkdir(audit, { recursive: true });
    await fs.appendFile(path.join(audit, 'desktop-runtime-address.jsonl'), JSON.stringify({
      at_utc: new Date().toISOString(),
      source: 'mcp_servers.node_repl.env.SKY_CUA_NATIVE_PIPE_DIRECTORY',
      changed_from_copied_environment: desktopPipe !== process.env.SKY_CUA_NATIVE_PIPE_DIRECTORY
    }) + '\n');
  } catch (error) {
    process.stderr.write(`Native startup audit unavailable (${error.code ?? error.name}).\n`);
  }
}
const catalog = [...execution.tools.filter(tool => addedNames.has(tool.name)), ...settings.tools, latestWaveTool];
const latestViews = latestExecutionViews(retained, settings.issueCellGrant, meta=>authority(meta).sessionScope, usesNativeWidgets, settings.firstRulesNotice);
const metrics=activity();
function finishCall(id,data,result,...extra){
  const wire=latestViews.finish(id,data,result,...extra);
  metrics.finish(id,wire,result);
  return wire;
}
const rounds = createInputRounds(latestViews);
const presentation = nativePresentation(catalog, retained, processes.read, release, {
  rounds,
  resources: settings.resources,
  localRuntimeInfo:() => {
    const fields = name => execution.tools.find(t=>t.name===name)?.inputSchema?.properties;
    const routes = fields('exec_session_reset')?.language?.enum ?? [];
    return localRuntimeInfo(routes.map(n=>n==='js'?'node':n),fields('exec_wait')?.wait_ms?.maximum,IDLE_MS);
  },
  previewLineCount: () => settings.presentation().preview_lines,
  preferredFormat,
  readJobCard: execution.readJobCard,
  retainCodeModeParent: settings.retainCodeModeParent,
  presentReply: finishCall,
  observeKernel: (result, receipt, lane) => lane?.server.observe(result,receipt),
  onReplReady() {
    markReady();
    // Stock node_repl creates its private TempDir before replying to initialization.
    // Remember it before the client can leave the connection idle.
    try { nodeKernelAssets.remember?.(); }
    catch (error) {
      process.stderr.write(`Node REPL asset path unavailable at initialization (${error.code ?? error.message}).\n`);
    }
  },
});
attach(presentation);
let draining;
function closeBridge() {
  return draining ??= drain();
}
async function drain() {
  rounds.close();
  await Promise.allSettled([native.close(),execution.close()]);
  retained.close();
  await nodeKernelAssets.release?.().catch(error => process.stderr.write(String(error) + '\n'));
}
process.on('SIGTERM', async () => { await closeBridge(); process.exit(0); });

const equal = (a, b) => path.win32.normalize(a).replace(/[\\/]+$/, '').toLowerCase() === path.win32.normalize(b).replace(/[\\/]+$/, '').toLowerCase();
async function narrowDriveRoots(value, changes) {
  if (!value || value.type !== 'restricted') return;
  if (Array.isArray(value.entries)) {
    const entries = value.entries;
    const rewritten = [];
    for (const entry of entries) {
      const root = entry?.path?.type === 'path' ? entry.path.path : null;
      if (entry.access !== 'write' || typeof root !== 'string' || !/^[A-Za-z]:[\\/]$/.test(root)) { rewritten.push(entry); continue; }
      const children = await fs.readdir(root, { withFileTypes: true });
      const replacements = [];
      for (const child of children) {
        if (child.isSymbolicLink()) continue;
        const candidate = path.win32.join(root, child.name);
        // These Windows-maintained directories are sometimes inaccessible to the
        // current user. Granting them causes MXC setup to fail before execution.
        if (child.isDirectory() && ['recovery', 'system volume information'].includes(child.name.toLowerCase())) {
          try { const directory = await fs.opendir(candidate); await directory.close(); }
          catch (error) {
            if (error.code === 'EACCES' || error.code === 'EPERM') {
              changes.push({ inaccessible_path: candidate, omitted: true, reason: error.code });
              continue;
            }
            throw error;
          }
        }
        if (entries.some(rule => rule !== entry && rule?.path?.type === 'path' && typeof rule.path.path === 'string' && equal(rule.path.path, candidate))) continue;
        if (path.win32.dirname(candidate).toLowerCase() !== path.win32.normalize(root).toLowerCase()) throw new Error('Permission narrowing escaped original root');
        replacements.push({ ...entry, path: { ...entry.path, path: candidate } });
      }
      rewritten.push(...replacements);
      changes.push({ original_root: root, replacement_paths: replacements.map(item => item.path.path), root_creation_allowed: false, symlink_children_allowed: false });
    }
    value.entries = rewritten;
  }
}

for await (const line of readline.createInterface({ input: process.stdin, crlfDelay: Infinity })) {
  if (!line.trim()) continue;
  let message, view;
  try {
    message = JSON.parse(line);
    message = acceptPacket(message);
    message = normalizeNodeInvocation(message);
    if (message.method==='codex/connection/close' && message.params?.leaseId) rounds.close(message.params.leaseId);
    if (inputContinuation(message)) {
      // The REPL requested additional input. Transport it to the original
      // kernel without preparing another revision, export or widget.
      const {lane,reviewedEpoch}=presentation.resume(message);
      await lane.server.write(message,reviewedEpoch);
      continue;
    }
    if(message.method==='tools/call'&&message.params?.name==='native_view_archive'&&message.params?.arguments?.workbench===true){
      const {id,params}=message;
      const reply=result=>process.stdout.write(JSON.stringify({jsonrpc:'2.0',id,result})+'\n');
      void import('./native-workbench.mjs').then(({readWindow})=>readWindow(params.arguments,params._meta,
        {execution,authority,codexHome,packages})).then(reply,()=>reply({
          content:[{type:'text',text:'Диапазон недоступен в этом чате. Повторите просмотр по исходной ссылке.'}],isError:true}));
      continue;
    }
    if (latestViews.handles(message)) {
      void latestViews.read(message).then(result => {
        process.stdout.write(JSON.stringify({jsonrpc:'2.0',id:message.id,result}) + '\n');
      }).catch(() => {
        process.stdout.write(JSON.stringify({jsonrpc:'2.0',id:message.id,error:{code:-32603,message:'Не удалось прочитать пакет Native.'}}) + '\n');
      });
      continue;
    }
    if (message.method === 'notifications/cancelled') {
      rounds.cancel(message.params?.requestId);
      latestViews.finish(message.params?.requestId);
      if (execution.cancelRequest(message.params?.requestId)) continue;
    }
    const requestMeta = message.method === 'tools/call' ? message.params?._meta : undefined;
    if(requestMeta&&message.id!==undefined){
      let scope;
      try{scope=authority(requestMeta).sessionScope}catch{}
      if(scope)metrics.begin(message,scope,Buffer.byteLength(line));
    }
    const parent = requestCodeModeParent(requestMeta);
    view = beginExecutionView(requestMeta, parent);
    const writeReply = response => {
      view?.finish?.();
      const wire = wireNativeReply(response, parent, undefined, () => settings.retainCodeModeParent(requestMeta), view?.order);
      process.stdout.write(finishCall(response.id, wire, response.result));
    };
    const settingsResult = settings.call(message);
    if (settingsResult) {
      const {id} = message;
      void Promise.resolve(settingsResult).then(result => {
        writeReply({jsonrpc:'2.0', id, result});
      }, () => {
        writeReply({jsonrpc:'2.0', id, error:{code:-32603, message:'Native settings request failed'}});
      });
      continue;
    }
    // Resolve the revision once, before dispatch. Neither the child kernel nor
    // the language-specific validators should ever see editing instructions.
    let source, original,saveSource,guestFile;
    if (message.method==='tools/call' && message.id!==undefined && message.params?.name==='js') {
      let args=message.params.arguments;
      if(args && Object.hasOwn(args,'catalog')&&!Object.hasOwn(args,'op')) {
        const {id}=message;
        const call={...message,params:{...message.params,arguments:{title:args.title,output_format:args.output_format}}};
        latestViews.begin(call,view?.order);
        void catalogReply(packages,args,()=>authority(requestMeta)).then(result=>{
          if(args.output_format!=='raw')attachReportView(result,undefined,result._meta['native-execution/title']);
          writeReply({jsonrpc:'2.0',id,result});
        });
        continue;
      }
      original=originalInput(message.params);
      try {
        let scope;
        if(args&&Object.hasOwn(args,'script_path')&&
           (extraLanguages.includes(args.language)||guestLanguage(args.script_path))){
          const {prepareGuestFile}=await import('./native-guest-file.mjs');
          guestFile=await prepareGuestFile(args,authority(requestMeta),execution.readSourceFile);
          args=guestFile.args;
          message.params.arguments=args;
        }
        // Pin the checked interpreter for both the original and future edits.
        if(args?.project!==undefined&&args.project!==false&&!Object.hasOwn(args,'interpreter')&&
           !['op','edit','values'].some(k=>Object.hasOwn(args,k))&&!inlineJobOperation(args)&&
           (typeof args.code==='string'||typeof args.script_path==='string')){
          try{
            args=await resolveProjectPython(args,authority(requestMeta),execution.inspectEnvironment);
            message.params.arguments=args;
          }catch(error){throw Object.assign(error,{name:'NativeSourceError'});}
        }
        const dest=args?.save_source;
        if(args&&Object.hasOwn(args,'save_source')){
          if(dest!==false&&(Object.hasOwn(args,'op')||inlineJobOperation(args)||
              ['values','catalog','script_path'].some(k=>Object.hasOwn(args,k))||
              (!Object.hasOwn(args,'edit')&&typeof args.code!=='string')||
              !['report','raw','raw_view',undefined].includes(args.output_format)))
            throw Object.assign(Error('save_source требует code либо edit. Код не выполнялся.'),{name:'NativeSourceError'});
          args={...args};
          delete args.save_source;
          message.params.arguments=args;
        }
        if (args && !Object.hasOwn(args,'op') && (typeof args.code==='string'||Object.hasOwn(args,'edit')||Object.hasOwn(args,'code_ref'))) {
          let auth,plan;
          try { auth=authority(requestMeta);scope=auth.sessionScope; }
          catch(error) { if (dest!==undefined||Object.hasOwn(args,'edit')||Object.hasOwn(args,'code_ref'))throw error; }
          if(args.project!==undefined&&args.project!==false&&auth){
            try{args.project=projectRoot(args.project,args.cwd??auth.cwd);}
            catch(error){throw Object.assign(error,{name:'NativeSourceError'});}
          }
          if(dest!==undefined&&dest!==false){
            const {sourceDestination}=await import('./native-save-source.mjs');
            plan=sourceDestination(dest,auth,codexHome,execution.writeSourceFile);
          }
          const check=scope && (Object.hasOwn(args,'inputs') || Object.hasOwn(args,'load_versions') || Object.hasOwn(args,'load_parts'))
            ? effective=>exchange.preflight(scope,requestMeta.threadId,effective) : undefined;
          source=prepareRevision(retained,scope,args,check,plan);
          saveSource=source?.writer;
          if(plan&&!saveSource)throw Object.assign(Error('Нет доступного исходника. Код не выполнялся.'),{name:'NativeSourceError'});
          if (source?.args) message.params.arguments=source.args;
          if (source?.revision) {
            const rev=source.revision;
            const display=rev.code===undefined&&source.args?.code&&!['raw','raw_view'].includes(args.output_format)
              ?{...rev,code:source.args.code}:rev;
            source={revision:display,scope,control:source.control,
              explicit:Object.hasOwn(args,'edit')||Object.hasOwn(args,'code_ref'),
              raw:args.output_format==='raw'};
          }
        }
      } catch(error) {
        const text=error.name==='NativeSourceError'?error.message:'Не удалось проверить версию и профиль Native. Код не выполнялся.';
        latestViews.begin(message,view?.order);
        const kind=['python','powershell','bun'].includes(args?.language)?args.language:'js';
        const result=rejectedExecution(kind,args,text);
        if(error.recovery)result.structuredContent={...result.structuredContent,source_recovery:error.recovery};
        if(typeof args?.code!=='string' && args?.output_format!=='raw') {
          const title=executionTitle(kind,args??{});
          attachReportView(result,undefined,title);
        }
        writeReply({jsonrpc:'2.0',id:message.id,result});
        continue;
      }
      if(source?.exporting) {
        latestViews.begin(message,view?.order);
        const {id}=message;
        void saveSource().then(file=>{
          const title=args.title||'Экспортировать исходник';
          const result={content:[{type:'text',text:file.note}],...(!file.ok&&{isError:true}),
            _meta:{'native-execution/title':title,'native-execution/source-file':file},
            ...(args.output_format==='raw'&&{structuredContent:{...source.control.data,source_file:file}})};
          if(args.output_format!=='raw')attachReportView(result,undefined,title);
          writeReply({jsonrpc:'2.0',id,result});
        });
        continue;
      }
      if (source?.control) {
        const {text,data,title,inspection}=source.control;
        const caption=typeof args.title==='string' && args.title.trim().slice(0,80).toWellFormed() || title;
        const result={content:[{type:'text',text}]};
        if (title) result._meta={'native-execution/title':caption};
        if (inspection) result._meta['native-execution/source-inspection']=inspection;
        if (args.output_format==='raw') result.structuredContent=data;
        if (source.revision) {
          const {revision,scope}=source;
          const input={title:args.title,code:revision.code,language:revision.language,output_format:args.output_format};
          latestViews.begin({...message,params:{...message.params,arguments:input}},view?.order,{revision,scope,readOnly:args.edit?.action==='show'});
          if (args.output_format!=='raw') attachReportView(result,undefined,args.title);
        } else {
          latestViews.begin(message,view?.order);
          if (args.output_format!=='raw') attachReportView(result,undefined,caption);
        }
        writeReply({jsonrpc:'2.0',id:message.id,result});
        continue;
      }
    }
    let special;
    if(message.method==='tools/call'&&message.params?.name==='js'&&
        message.params.arguments&&Object.hasOwn(message.params.arguments,'project')&&
        !Object.hasOwn(message.params.arguments,'op')) {
      const args=message.params.arguments;
      try { message.params.arguments=prepareProjectCall(args,authority(requestMeta)); }
      catch(error) {
        latestViews.begin(message,view?.order,source);
        const result=rejectedExecution(args.language??'js',args,String(error.message));
        writeReply({jsonrpc:'2.0',id:message.id,result});
        continue;
      }
    }
    const requestArgs=message.params?.arguments;
    if(message.method==='tools/call'&&message.id!==undefined&&message.params?.name==='js'&&requestArgs&&
       (Object.hasOwn(requestArgs,'op')||extraLanguages.includes(requestArgs.language))) {
      try{
        const {workbench}=await import('./native-workbench.mjs');
        special=await workbench(requestArgs,{auth:authority(requestMeta),session:requestMeta.sessionId,codexHome,packages,guestFile,
          inspectEnvironment:execution.inspectEnvironment,discoverPrimary:execution.discoverPrimary,activity:metrics,profile:startProfile,release});
      }catch(error){
        const result=rejectedExecution('js',{},String(error.message).slice(0,700));
        latestViews.begin(message,view?.order);
        writeReply({jsonrpc:'2.0',id:message.id,result});continue;
      }
      if(special.result){
        const {result}=special;
        const caption=result._meta?.['native-execution/title']||requestArgs.title;
        latestViews.begin({...message,params:{...message.params,arguments:{title:caption,output_format:requestArgs.output_format}}},view?.order);
        if(requestArgs.output_format!=='raw')attachReportView(result,undefined,caption);
        writeReply({jsonrpc:'2.0',id:message.id,result});continue;
      }
    }
    const inline = special ? {call:{...message,params:{...message.params,name:'python',arguments:special.params}}} : inlineLanguageInvocation(message);
    if(inline?.values){
      const args=message.params.arguments;
      const titles={put:'Сохранить данные',read:'Прочитать сохранённые данные',capture:'Сохранить поток запуска',
        list:'Посмотреть версии данных',drop:'Удалить сохранённое значение'};
      const op=typeof args.values==='string' && Object.hasOwn(titles,args.values)?args.values:undefined;
      const title=typeof args.title==='string' && args.title.trim().slice(0,80).toWellFormed() ||
        titles[op] || 'Проверить запрос данных';
      // A storage operation is not a script. Keep it in the same tab group
      // without copying request values or selection paths into the widget.
      const call={...message,params:{...message.params,arguments:{title,output_format:args.output_format}}};
      latestViews.begin(call,view?.order);
      const reply=({text,data},failed=false)=>{
        const result={content:[{type:'text',text}],...(failed?{isError:true}:args.output_format==='raw'&&{structuredContent:data}),
          _meta:{'native-execution/title':title,'native-execution/values':op}};
        writeReply({jsonrpc:'2.0',id:message.id,result});
      };
      const fail=error=>reply({text:error.message},true);
      try {
        const auth=authority(requestMeta);
        exchange.authorize(auth.sessionScope,auth.thread);
        if(args.values==='capture') {
          void exchange.capture(auth,args,execution.captureStream).then(value=>reply(value),fail);
        } else {
          reply(exchange.metadata(auth.sessionScope,args));
        }
      } catch(error) {fail(error);}
      continue;
    }
    const executionCall = inline?.call ?? message;
    // Only resolved Native source revisions can request this private flag.
    // A repeated submission of unrelated code retains standard REPL semantics.
    if(executionCall.params?.name==='bun'&&source?.revision?.action==='rerun'){
      executionCall.params.arguments[Symbol.for('native-execution/bun-rerun')]=true;
    }
    if(saveSource&&executionCall.params?.arguments)executionCall.params.arguments[Symbol.for('native-execution/save-source')]=saveSource;
    settings.applyDefaults(executionCall);
    const visibleCall=special?{...message,params:{...message.params,arguments:{...special.display,
      ...(guestFile&&{script_path:guestFile.path}),
      ...(!requestArgs.op && {args:requestArgs.args,inputs:requestArgs.inputs}),
      title:special.title,output_format:requestArgs.output_format}}}:executionCall;
    const argumentTicket=latestViews.begin(visibleCall, view?.order,source);
    if (inline?.error) {
      const args = message.params.arguments;
      const runtime = Object.hasOwn(args, 'language') ? args.language : 'js';
      const result = rejectedExecution(typeof runtime === 'string' ? runtime : '', args, inline.error);
      writeReply({jsonrpc:'2.0', id:message.id, result});
      continue;
    }
    if ((inline?.runScript || addedNames.has(executionCall.params?.name)) && execution.handles(executionCall)) {
      const { id } = executionCall;
      if (argumentTicket && executionCall.params.arguments)
        executionCall.params.arguments[Symbol.for('native-execution/argument-ticket')]=argumentTicket;
      // The widget decorates only the initial call. A later wait has no
      // source argument, so pass its immutable identity to the job itself.
      if (source?.revision && executionCall.params.arguments) {
        const {ref,version,lines}=source.revision;
        executionCall.params.arguments[Symbol.for('native-execution/source-ticket')]={
          explicit:source.explicit, revision:{ref,version,lines}
        };
      }
      void execution.call(executionCall, latestViews.backgroundObserver(id)).then(result => {
        if (result === undefined) {
          latestViews.finish(id);
          return view?.finish?.();
        }
        const {name, arguments:args} = executionCall.params;
        const format = args?.output_format;
        const title = result._meta?.['native-execution/title'] ?? executionTitle(name, args ?? {});
        if (format === 'raw_view') attachRawView(result, undefined, undefined, title);
        if (format === 'report' || format === undefined) attachReportView(result, undefined, title);
        writeReply({jsonrpc:'2.0', id, result});
      }, error => {
        writeReply({jsonrpc:'2.0', id, error:{code:-32603, message:String(error)}});
      });
      continue;
    }
    let nodeAuth;
    if (message.method==='tools/call' && ['js','js_reset'].includes(message.params.name)) {
      const args=message.params.arguments??{};
      try { nodeAuth=authority(requestMeta); }
      catch(error) {
        if (nodeLocalOptions.some(k=>Object.hasOwn(args,k))) throw error;
      }
    }
    if (message.method === 'tools/call') {
      const meta = message.params?._meta;
      if (meta) {
        const current = meta['codex/sandbox-state'] ?? meta['codex/sandbox-state-meta'];
        if (current) {
          const changes = [];
          const state = structuredClone(current);
          if (state.permissionProfile?.type === 'managed') await narrowDriveRoots(state.permissionProfile.file_system, changes);
          if (changes.length) {
            if (meta['codex/sandbox-state']) meta['codex/sandbox-state'] = state;
            if (meta['codex/sandbox-state-meta']) meta['codex/sandbox-state-meta'] = state;
            await fs.mkdir(audit, { recursive: true });
            await fs.appendFile(path.join(audit, 'permission-compatibility.jsonl'), JSON.stringify({ at_utc: new Date().toISOString(), method: message.params.name, changes, unknown_fields_preserved: true, network_policy_unchanged: true }) + '\n');
          }
        }
      }
    }
    if (message.method === 'resources/read' && (typeof message.id === 'number' || typeof message.id === 'string')) {
      const uri = message.params?.uri;
      // A successful read with no HTML leaves the saved result in the stock card.
      if (isLegacyExecutionView(uri)) {
        const response = {jsonrpc:'2.0', id:message.id, result:{contents:[]}};
        process.stdout.write(JSON.stringify(response) + '\n');
        continue;
      }
      const resource = rawViewResource(uri) ?? settings.resource(uri);
      if (resource) {
        process.stdout.write(JSON.stringify({jsonrpc:'2.0', id:message.id, result:await resource}) + '\n');
        continue;
      }
      if (typeof uri === 'string' && uri.startsWith('ui://native-execution/')) {
        const error = {code:-32002, message:'Ресурс Native не найден.', data:{uri}};
        process.stdout.write(JSON.stringify({jsonrpc:'2.0', id:message.id, error}) + '\n');
        continue;
      }
    }
    const localResponse = await presentation.localResponse(message);
    if (localResponse) {
      writeReply(localResponse);
      continue;
    }
    const args=nodeAuth ? message.params.arguments??{} : {};
    let transfer;
    if(nodeAuth)nodeAuth.project=environmentRoot(args);
    if(nodeAuth && message.params.name==='js'){
      try { transfer=exchange.prepare(nodeAuth.sessionScope,nodeAuth.thread,args); }
      catch(error) {
        // A missing input or stale version is a tool outcome, not a broken MCP transport.
        writeReply({jsonrpc:'2.0', id:message.id, result:rejectedExecution('js',args,error.message)});
        continue;
      }
    }
    const lane=await native.route(message,nodeAuth);
    const enabled=processes.prepare(message,transfer?.frame);
    if(transfer&&!enabled)throw Error('Хост не передал проверенные метаданные обмена. Код не выполнялся.');
    const routed=nodeAuth && (args.session_id!==undefined || lane.name!=='main');
    if(nodeAuth) for(const field of nodeLocalOptions)delete args[field];
    presentation.request(message, view?.order, view?.finish,{lane,transfer,routed,original,saveSource});
    await lane.server.write(message);
  } catch (error) {
    view?.finish?.();
    presentation.abandon(message?.id);
    if (message?.id !== undefined) {
      const response = {jsonrpc:'2.0', id:message.id, error:{code:-32603, message:'Native REPL compatibility failed closed: ' + String(error)}};
      const wire = wireNativeReply(response);
      process.stdout.write(finishCall(message.id, wire));
    } else {
      process.stderr.write(String(error) + '\n');
    }
  }
}
await closeBridge();
