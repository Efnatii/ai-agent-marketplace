import path from "node:path";
import {pathToFileURL} from "node:url";
import {randomBytes} from "node:crypto";
import {reportScope} from "./native-repl-card-budget.mjs";
import {processCallKey} from "./native-node-process-observer.mjs";
import {extractReceipt,requestMarker} from "./native-node-receipt-wire.mjs";
import {rawCardByteLimit} from "./native-raw-view.mjs";

export function nodeProcessReceiptChannel() {
  const uri=pathToFileURL(path.join(import.meta.dirname,"native-node-receipt-kernel.mjs")).href;
  const secret=randomBytes(32).toString("hex");
  const token=randomBytes(16).toString("hex");
  const install="try { (await import("+JSON.stringify(uri)+")).installNodeReceiptChannel(nodeRepl,"+
    [secret,token].map(value=>JSON.stringify(value)).join(",")+"); } catch {}";

  return {
    banner(previous) {
      return previous?.trim() ? "await (async () => {\n"+previous+"\n})();\n"+install : install;
    },
    prepare(message,frame) {
      if (message.method!=="tools/call" || message.params?.name!=="js") return;
      const {arguments:args,_meta:meta}=message.params;
      if (!meta) return;
      delete meta[requestMarker];
      delete meta['native-js/transfer'];
      const state=meta["codex/sandbox-state"] ?? meta["codex/sandbox-state-meta"];
      const profile=state?.permissionProfile;
      const unrestricted=profile?.type==="disabled";
      const managed=profile?.type==="managed" && state.useMxc===true;
      if (!(unrestricted || managed) || !reportScope(meta) || !processCallKey(meta)) return;
      if (typeof args?.code === "string" && ([undefined, "report", "raw_view"].includes(args.output_format) ||
          (args.output_format === "raw" && (frame || args.code.length <= rawCardByteLimit)))) {
        meta[requestMarker]=token;
        if (frame) meta['native-js/transfer']=frame;
        return true;
      }
    },
    read(key,result) {
      return key ? extractReceipt(result,secret,key) : null;
    },
  };
}
