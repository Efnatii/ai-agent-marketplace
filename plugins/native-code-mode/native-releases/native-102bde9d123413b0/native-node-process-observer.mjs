import childProcess from "node:child_process";
import {subscribe,unsubscribe} from "node:diagnostics_channel";
import {createHash} from "node:crypto";
import {errorMonitor} from "node:events";
import {syncBuiltinESMExports} from "node:module";
import path from "node:path";
import {URL,fileURLToPath} from "node:url";
import {isProxy} from "node:util/types";
import {describeLaunch, maxCountedOmissions} from "./native-process-launch-details.mjs";

export {renderObservedProcesses as renderObservedNodeProcesses} from "./native-process-launch-details.mjs";

const startEvent = "tracing:child_process.spawn:start";
const errorEvent = "tracing:child_process.spawn:error";
const word = value => typeof value === "string" && /^[A-Z0-9_]{1,32}$/.test(value) ? value : null;
const pidOf = child => Number.isInteger(child?.pid) && child.pid > 0 ? child.pid : null;
const data = (object,key) => Object.getOwnPropertyDescriptor(object,key)?.value;
const urlHref = Object.getOwnPropertyDescriptor(URL.prototype,"href").get;

function syncLaunch([file, positional, supplied]) {
  if (typeof file !== "string" || isProxy(positional)) return null;
  const hasArgs = Array.isArray(positional);
  const options = hasArgs || positional == null ? supplied : positional;
  if (options != null && (typeof options !== "object" || isProxy(options))) return null;
  // Copy descriptors only. A second getter or proxy read could change the call.
  const fields = Object.getOwnPropertyDescriptors(options ?? {});
  if (Reflect.ownKeys(fields).some(key=>fields[key].enumerable && !Object.hasOwn(fields[key],"value"))) return null;
  if (fields.shell?.enumerable && fields.shell.value) return null;
  let cwd = fields.cwd?.enumerable ? fields.cwd.value : undefined;
  if (cwd != null && typeof cwd !== "string" && !isProxy(cwd)) {
    try { cwd=fileURLToPath(Reflect.apply(urlHref,cwd,[])); } catch {}
  }
  const argv = [file];
  if (hasArgs) {
    for (let index=0;index<Math.min(13,positional.length);index++) argv.push(data(positional,index));
  }
  return describeLaunch(file,argv,cwd);
}

function observeSyncSpawns(begin) {
  const originals = new Map();
  const stop = () => {
    for (const [name,{original,wrapped}] of originals) {
      if (childProcess[name] === wrapped) childProcess[name] = original;
    }
    if (originals.size) syncBuiltinESMExports();
  };
  try {
    for (const name of ["spawnSync","execFileSync"]) {
      const original = childProcess[name];
      const wrapped = new Proxy(original,{
        apply(target, receiver, args) {
          let finish;
          try { finish=begin(name,args); } catch {}
          if (!finish) return Reflect.apply(target,receiver,args);
          let completed=false, outcome;
          try {
            outcome=Reflect.apply(target,receiver,args);
            completed=true;
            return outcome;
          } catch (error) {
            outcome=error;
            throw error;
          } finally {
            try { finish(outcome,completed); } catch {}
          }
        },
      });
      childProcess[name]=wrapped;
      originals.set(name,{original,wrapped});
    }
    syncBuiltinESMExports();
  } catch { try { stop(); } catch {} }
  return stop;
}

export function processCallKey(meta) {
  const ids = [meta?.threadId,meta?.sessionId,meta?.itemId,meta?.callId];
  if (ids.some(id=>typeof id !== "string" || !id.length || id.length > 512)) return null;
  return createHash("sha256").update(JSON.stringify(ids)).digest("hex");
}

export function observeNodeProcesses(getMeta, onReceipt, onEvict) {
  const calls = new Map();
  const live = new Map();
  let stopped = false;
  let withoutCall = 0;
  let seq = 0;

  function changed(key,bucket,includeRecords = true) {
    try {if (calls.get(key) === bucket) onReceipt?.(key,bucket,includeRecords);} catch {}
  }
  function evict(key) {
    calls.delete(key);
    try {onEvict?.(key);} catch {}
  }
  function bucketFor(key) {
    if (!calls.has(key)) {
      if (calls.size >= 64) evict(calls.keys().next().value);
      calls.set(key,{records:[],omitted:0});
    }
    return calls.get(key);
  }
  function hasRoom(key,bucket,limited=false) {
    if (bucket.records.length < 8 && !limited) return true;
    if (bucket.omitted < maxCountedOmissions) {
      bucket.omitted++;
      changed(key,bucket,false);
    }
    return false;
  }
  function onStart({process:child,options}={}) {
    try {
      if (stopped || typeof options?.file !== "string" || !Array.isArray(options.args) || typeof child?.once !== "function") return;
      const key = processCallKey(getMeta());
      if (!key) {withoutCall++;return;}
      const bucket = bucketFor(key);
      if (!hasRoom(key,bucket,live.size >= 64)) return;
      // Resolve an inherited cwd in this process. Never touch the environment.
      const launch = describeLaunch(options.file,options.args,options.cwd);
      const time = performance.now();
      const row = {sequence:++seq,...launch,state:"starting",pid:null,exitCode:null,signal:null,error:null,elapsedMs:null};
      bucket.records.push(row);
      const pid = () => {row.pid = pidOf(child) ?? row.pid;};
      const start = () => {pid();if(row.pid && row.state === "starting") {row.state="running";changed(key,bucket);}};
      const fail = error => {
        pid();
        row.error = word(error?.code) ?? "ERROR";
        if (!row.pid) finish(null,null);
        else changed(key,bucket);
      };
      const finish = (code,signal) => {
        pid();
        row.exitCode = Number.isInteger(code) ? code : null;
        row.signal = word(signal);
        row.state = !row.pid && row.error ? "launch_failed" : "exited";
        row.elapsedMs = Math.round((performance.now()-time)*100)/100;
        detach();
        changed(key,bucket);
      };
      const detach = () => {
        live.delete(child);
        child.removeListener("spawn",start);
        child.removeListener(errorMonitor,fail);
        child.removeListener("exit",finish);
        child.removeListener("close",finish);
      };
      live.set(child,{row,fail,detach});
      child.once("spawn",start);
      child.on(errorMonitor,fail);
      child.once("exit",finish);
      child.once("close",finish);
      changed(key,bucket);
    } catch {}
  }
  function onTraceError({process:child,error}={}) {
    try {if(error)live.get(child)?.fail(error);} catch {}
  }
  function onSyncStart(name,args) {
    if (stopped) return;
    const key=processCallKey(getMeta());
    if (!key) return;
    const launch=syncLaunch(args);
    if (!launch) return;
    const time=performance.now();
    return (outcome,completed) => {
      // execFileSync returns only stdout on success. Node guarantees exit code 0.
      const stdoutOnly=completed && name==="execFileSync";
      if (!stdoutOnly && (!outcome || typeof outcome!=="object" || isProxy(outcome) ||
          !Object.hasOwn(outcome,"output") || !Object.hasOwn(outcome,"status"))) return;
      const bucket=bucketFor(key);
      if (!hasRoom(key,bucket)) return;
      const reportedPid=stdoutOnly ? null : data(outcome,"pid");
      const pid=Number.isInteger(reportedPid) && reportedPid>0 ? reportedPid : null;
      const status=stdoutOnly ? 0 : data(outcome,"status");
      const exitCode=Number.isInteger(status) ? status : null;
      const signal=stdoutOnly ? null : word(data(outcome,"signal"));
      const failure=stdoutOnly ? null : data(outcome,"error");
      const error=word(failure && typeof failure==="object" && !isProxy(failure) ? data(failure,"code") :
        !completed ? data(outcome,"code") : null) ?? (failure ? "ERROR" : null);
      bucket.records.push({
        sequence:++seq,...launch,pid,exitCode,signal,error,
        state:!pid && error ? "launch_failed" : "exited",
        elapsedMs:Math.round((performance.now()-time)*100)/100,
      });
      changed(key,bucket);
    };
  }

  subscribe(startEvent,onStart);
  subscribe(errorEvent,onTraceError);
  const stopSync=observeSyncSpawns(onSyncStart);
  return {
    read(meta) {
      const data = calls.get(processCallKey(meta));
      if (!data) return null;
      return {records:data.records.map(row=>({...row,args:[...row.args]})),omitted:data.omitted};
    },
    withoutCall:()=>withoutCall,
    stop() {
      if(stopped)return;
      stopped=true;
      unsubscribe(startEvent,onStart);
      unsubscribe(errorEvent,onTraceError);
      try {stopSync();} catch {}
      for(const {detach} of live.values())detach();
      for (const key of calls.keys()) evict(key);
    },
  };
}

