import { defaultPort } from "./bridge-contract.mjs";

const state = document.querySelector("#state");
const enabled = document.querySelector("#enabled");
const { enabled: saved } = await chrome.storage.local.get("enabled");
enabled.checked = saved !== false;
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
await update();
setInterval(update, 1600);
