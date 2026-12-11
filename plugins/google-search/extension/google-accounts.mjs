import { maxGoogleAccount } from "./bridge-contract.mjs";

async function probeAccounts(maxIndex) {
  const accounts = new Map();
  for (let index = 0; index <= maxIndex; index++) {
    try {
      const url = new URL("/search", location.origin);
      url.searchParams.set("q", "Google");
      url.searchParams.set("authuser", String(index));
      const response = await fetch(url, { credentials: "same-origin", signal: AbortSignal.timeout(1800) });
      if (!response.ok || new URL(response.url).origin !== location.origin) continue;
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      const account = Array.from(page.querySelectorAll('a[aria-label], button[aria-label]')).find(el =>
        /^(?:Google Account|Аккаунт Google)\s*:/iu.test(el.getAttribute("aria-label") ?? ""));
      if (!account) continue;
      const label = account.getAttribute("aria-label");
      const email = label.match(/[\w.+-]+@[\w.-]+\.[a-z]{2,}/iu)?.[0];
      if (!email || accounts.has(email.toLowerCase())) continue;
      const name = label.replace(/^[^:]+:\s*/u, "").replace(email, "").replace(/[()]/gu, "").trim();
      accounts.set(email.toLowerCase(), { index, email, name: name || email });
    } catch {
      // One unavailable slot does not invalidate the other signed-in accounts.
    }
  }
  return [...accounts.values()];
}

export async function scanGoogleAccounts(tabId) {
  const [packet] = await chrome.scripting.executeScript({
    target: { tabId }, func: probeAccounts, args: [maxGoogleAccount],
  });
  return packet?.result ?? [];
}
