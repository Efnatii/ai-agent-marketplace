import { allowedPage } from "./bridge-contract.mjs";
import { extractResults } from "./serp-dom.mjs?v=1.6.6";

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (message?.target !== "search-offscreen" || sender.id !== chrome.runtime.id || sender.tab) return;
  const { provider, mode, limit, address, html } = message;
  if (!allowedPage(provider, address) || typeof html !== "string" || html.length > 8_000_000) return;
  try {
    reply(extractResults(mode, limit, html, address));
  } catch {
    reply({ status: "layout_unrecognized", results: [] });
  }
});
