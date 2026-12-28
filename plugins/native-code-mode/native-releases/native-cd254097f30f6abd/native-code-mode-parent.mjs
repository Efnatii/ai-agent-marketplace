import {truncatedNativeResult} from './native-raw-view.mjs';

const parentField = 'native-execution/code-mode-parent';
const childId = /^exec-[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/iu;
const itemId = /^[a-z\d_-]{1,128}$/iu;

export const isCodeModeItemId = value => typeof value === 'string' && itemId.test(value);

function validParent(child, parent) {
  return typeof child === 'string' && childId.test(child) &&
    isCodeModeItemId(parent) && parent !== child;
}

export function requestCodeModeParent(meta) {
  if (validParent(meta?.callId, meta?.itemId)) return meta.itemId;
}

export function codeModeResultMetadata(metadata, parent) {
  return {...metadata, [parentField]:parent};
}

export function savedNativePageResult(block) {
  if (block?.type !== 'text' || typeof block.text !== 'string' ||
      block.text.length > 64 * 1024 || !block.text.startsWith('{')) return;
  let result;
  try { result = JSON.parse(block.text); } catch { return; }
  if (result?.isError !== false || !Array.isArray(result.content) || result.content.length !== 1) return;
  const meta = result._meta;
  const linked = meta && Object.keys(meta).length === 1 && typeof meta[parentField] === 'string';
  if (Object.keys(result).length === (linked ? 3 : 2)) return result;
}

export function recordedCodeModeParent(item, retainedParents) {
  // This field is on the host item, outside the MCP server's reply.
  const origin = item.codeMode;
  if (typeof origin?.cellId === 'string' && origin.cellId.length > 0 &&
      validParent(item.id, origin.itemId)) return origin.itemId;
  if (item.server !== 'native_js') return;
  const parent = item.result?._meta?.[parentField] ?? retainedParents?.get(item.id);
  if (validParent(item.id, parent)) return parent;
  if (item.tool === 'js_read_report' || item.tool === 'exec_output') {
    if (item.result?.content?.length !== 1) return;
    const saved = savedNativePageResult(item.result.content[0]);
    const [link] = saved?.content ?? [];
    const name = item.tool === 'exec_output' ? item.arguments?.stream : 'native-js-report-page.json';
    if (typeof name !== 'string' || link?.type !== 'resource_link' || link.name !== name ||
        typeof link.uri !== 'string' || !link.uri.startsWith('data:application/json;base64,')) return;
    const savedParent = saved._meta?.[parentField];
    if (validParent(item.id, savedParent)) return savedParent;
    return;
  }
  const {output_format:format, language} = item.arguments ?? {};
  if (item.tool !== 'js' || language !== undefined || format !== 'raw') return;
  const saved = truncatedNativeResult(item, {requireNodeRaw:true});
  const savedParent = saved?._meta?.[parentField];
  if (validParent(item.id, savedParent)) return savedParent;
}

export function recordedCodeModeCallId(item) {
  const origin = item.codeMode;
  if (typeof origin?.cellId === 'string' && origin.cellId.length > 0 &&
      validParent(item.id, origin.callId)) return origin.callId;
}
