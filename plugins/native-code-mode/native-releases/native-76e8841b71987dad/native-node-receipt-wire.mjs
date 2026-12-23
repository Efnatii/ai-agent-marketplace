import { createHmac, timingSafeEqual } from "node:crypto";
import {maxCountedOmissions} from "./native-process-launch-details.mjs";
import {VALUE_BYTES} from './native-value-codec.mjs';
export const marker = "native-node-process-v1:";
export const requestMarker = "native-js/process-report";
export {maxCountedOmissions} from "./native-process-launch-details.mjs";
const maxFrameChars = 6000;
const maxFrames = 25;
const maxFileBytes = 4096;
const maxFileFrameChars = 2 * maxFileBytes + 32;
const maxFileFrames = 13;
const frameOverhead = marker.length+66;
const maxWireChars = (frameOverhead+maxFrameChars)*maxFrames +
  (frameOverhead+32)*maxFileFrames+maxFileFrameChars +
  (frameOverhead+JSON.stringify({omitted:maxCountedOmissions}).length)*maxCountedOmissions;
const sign = (secret, key, body) => createHmac("sha256",secret).update(key).update(":").update(body).digest("hex");

export function encodeReceipt(secret,key,receipt) {
  let body=JSON.stringify(receipt);
  if (receipt.exported !== undefined) {
    return body.length<=VALUE_BYTES+32 ? marker+sign(secret,key,body)+":"+body+"\n" : "";
  }
  if (receipt.fileChanges !== undefined) {
    return body.length <= maxFileFrameChars && Buffer.byteLength(receipt.fileChanges) <= maxFileBytes
      ? marker+sign(secret,key,body)+":"+body+"\n" : "";
  }
  if (body.length>maxFrameChars && receipt.records?.some(row=>row.target)) {
    // Keep launch rows and outcomes within the existing wire budget.
    const records=receipt.records.map(({target,...row})=>row);
    body=JSON.stringify({...receipt,records,targetsOmitted:true});
    if (body.length>maxFrameChars) body=JSON.stringify({...receipt,records});
  }
  return body.length<=maxFrameChars ? marker+sign(secret,key,body)+":"+body+"\n" : "";
}

export function extractReceipt(result,secret,key) {
  if (!Array.isArray(result?.content)) return null;
  let receipt = null;
  const content = [];
  for (const block of result.content) {
    const source=block?.type==="text" && block.text;
    if (typeof source!=="string" || !source.startsWith(marker) || source.length>maxWireChars+VALUE_BYTES+256) {
      content.push(block);
      continue;
    }
    let valid=true, records=null, omitted=0, targetsOmitted=false;
    let fileChanges=receipt?.fileChanges;
    let kernelStarted=receipt?.kernelStarted;
    let exported=receipt?.exported;
    const lines=source.endsWith("\n") ? source.slice(0,-1).split("\n") : source.split("\n");
    for(const line of lines) {
      const digest=line.slice(marker.length,marker.length+64);
      const body=line.slice(marker.length+65);
      if (body.length>VALUE_BYTES+32 || !line.startsWith(marker) || line[marker.length+64]!==":" || !/^[0-9a-f]{64}$/.test(digest) ||
          !timingSafeEqual(Buffer.from(digest,"hex"),Buffer.from(sign(secret,key,body),"hex"))) {
        valid=false;
        break;
      }
      let latest;
      try {latest=JSON.parse(body);} catch {valid=false;break;}
      if (latest?.exported && Object.keys(latest).length===1 && !exported) {
        exported=latest.exported;
        continue;
      }
      if(body.length>maxFileFrameChars){valid=false;break;}
      if (latest?.kernelStarted === true && Object.keys(latest).length === 1) {
        kernelStarted = true;
        continue;
      }
      if (typeof latest?.fileChanges === "string" && Object.keys(latest).length === 1) {
        const combined = fileChanges ? fileChanges+"\n"+latest.fileChanges : latest.fileChanges;
        if (!latest.fileChanges || Buffer.byteLength(combined) > maxFileBytes) {
          valid=false;
          break;
        }
        fileChanges = combined;
        continue;
      }
      if (body.length>maxFrameChars || !Number.isSafeInteger(latest?.omitted) || latest.omitted<0 || latest.omitted>maxCountedOmissions ||
          (Object.hasOwn(latest,"records") ? !Array.isArray(latest.records) || latest.records.length>8 : latest.omitted===0)) {
        valid=false;
        break;
      }
      if (latest.records) {
        records=latest.records;
        targetsOmitted=latest.targetsOmitted===true;
      }
      omitted=Math.max(omitted,latest.omitted);
    }
    if (valid) receipt={
      ...(kernelStarted && {kernelStarted:true}),
      ...(exported && {exported}),
      records:records ?? receipt?.records ?? [],omitted:Math.max(omitted,receipt?.omitted ?? 0),
      ...((records ? targetsOmitted : receipt?.targetsOmitted)&&{targetsOmitted:true}),
      ...(fileChanges && {fileChanges}),
    };
    else content.push(block);
  }
  if (receipt) result.content=content;
  return receipt;
}

