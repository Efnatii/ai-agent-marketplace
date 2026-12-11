import { defaultPort } from "./bridge-contract.mjs";

const state = document.querySelector("#state");
const enabled = document.querySelector("#enabled");
const allowActiveTab = document.querySelector("#allow-active-tab");
const { enabled: saved, allowActiveTab: savedActiveTab } = await chrome.storage.local.get(["enabled", "allowActiveTab"]);
enabled.checked = saved !== false;
allowActiveTab.checked = savedActiveTab === true;
async function update() {
  if (!enabled.checked) {
    state.textContent = "Приём запросов выключен в этом профиле.";
    return;
  }
  try {
    const response = await fetch(`http://127.0.0.1:${defaultPort}/health`, { signal: AbortSignal.timeout(1500) });
    const { status } = await response.json();
    state.textContent = status === "ready" ? "Готов к запросам Google и Яндекса."
      : status === "multiple_extensions" ? "Оставьте приём запросов в одном профиле браузера."
      : "Ожидаю подключения расширения.";
  } catch {
    state.textContent = "Локальный мост не запущен.";
  }
}
enabled.addEventListener("change", async () => {
  await chrome.storage.local.set({ enabled: enabled.checked });
  await update();
});
allowActiveTab.addEventListener("change", async () => {
  await chrome.storage.local.set({ allowActiveTab: allowActiveTab.checked });
});
await update();
setInterval(update, 1600);
