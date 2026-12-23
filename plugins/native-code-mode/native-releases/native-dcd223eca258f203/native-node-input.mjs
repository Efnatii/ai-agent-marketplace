// A tools/call can span multiple JSON-RPC requests. The unmodified Node REPL
// decides whether the input is sufficient. This module never answers a prompt.
import {isDeepStrictEqual} from 'node:util';

export function originalInput(params) {
  // The bridge replaces top-level fields (including sandbox compatibility and
  // receipt fields). Keep the client view for comparing a later continuation.
  const {requestState, inputResponses, ...base} = params;
  if (base.arguments) base.arguments = {...base.arguments};
  if (base._meta) {
    base._meta = {...base._meta};
    delete base._meta.progressToken;
  }
  return base;
}

export function inputContinuation(message) {
  return message.method === 'tools/call' && message.params?.name === 'js' &&
    (Object.hasOwn(message.params, 'requestState') || Object.hasOwn(message.params, 'inputResponses'));
}

const expired = () => Error('Продолжение проверки Node недоступно или изменилось. Код не выполнялся.');
const dataObject = value => value && typeof value === 'object' && !Array.isArray(value);

// Transient and local to one stdio process. Nothing from an approval round is
// written to the revision store, report, or logs.
export function createInputRounds(views, {clock=globalThis, lifetime=300000,
  limit=64, byteLimit=32*1024*1024}={}) {
  const waiting = new Map();
  let bytes=0;
  function release(state, discard) {
    const slot = waiting.get(state);
    if (!slot) return;
    waiting.delete(state);
    clock.clearTimeout(slot.timer);
    bytes-=slot.cost;
    slot.request.lane.reviewing--;
    if (discard) {
      slot.request.finishView?.();
      views.finish(slot.parked);
    }
    return slot;
  }
  function pause(id, request, result) {
    const state=result.requestState;
    if (typeof state !== 'string' || !state || state.length>4096 || waiting.has(state) ||
        !dataObject(result.inputRequests) || !Object.keys(result.inputRequests).length ||
        waiting.size>=limit) return false;
    const {original,forwarded,lane}=request;
    if (!original || !forwarded || !lane) return false;
    const cost=Buffer.byteLength(JSON.stringify([original,forwarded]));
    if (cost>byteLimit-bytes) return false;
    const parked=Symbol();
    views.move(id,parked);
    const timer=clock.setTimeout(()=>release(state,true),lifetime);
    timer.unref?.();
    lane.reviewing=(lane.reviewing??0)+1;
    bytes+=cost;
    waiting.set(state,{request,parked,id,cost,timer,server:lane.server,epoch:lane.server.epoch,
      fields:Object.keys(result.inputRequests),lease:original._meta?.['codex/connectionLease']});
    return true;
  }
  function take(message) {
    const {params,id}=message;
    const {requestState:state,inputResponses:answers}=params;
    const slot=waiting.get(state);
    if (!slot || id===slot.id || !dataObject(answers) ||
        Object.keys(answers).length!==slot.fields.length ||
        !slot.fields.every(k=>Object.hasOwn(answers,k)) ||
        !isDeepStrictEqual(originalInput(params),slot.request.original)) throw expired();
    const {request,server,parked}=slot;
    if (request.lane.server!==server || !server.resident || server.epoch!==slot.epoch) {
      release(state,true);
      throw expired();
    }
    // Keep the exact code, transfer snapshot, connection, and narrowed policy
    // presented for review. Only the RPC id, token and input round are new.
    release(state,false);
    const meta={...request.forwarded._meta};
    if (Object.hasOwn(params._meta??{},'progressToken')) meta.progressToken=params._meta.progressToken;
    else delete meta.progressToken;
    message.params={...request.forwarded,_meta:meta,requestState:state,inputResponses:answers};
    views.move(parked,id);
    request.reviewedEpoch=slot.epoch;
    return request;
  }
  function cancel(id) {
    if (typeof id!=='string' && typeof id!=='number') return;
    for (const [key,slot] of waiting) if (slot.id===id) release(key,true);
  }
  function close(lease) {
    for (const [key,slot] of waiting) {
      if (!arguments.length || isDeepStrictEqual(lease,slot.lease) || lease===slot.lease?.leaseId) release(key,true);
    }
  }
  return {pause,take,close,cancel};
}
