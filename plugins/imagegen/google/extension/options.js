const DEFAULT_URL = "http://127.0.0.1:15551";

document.addEventListener("DOMContentLoaded", async () => {
  const input = document.getElementById("serverUrl");
  const searchWindowMode = document.getElementById("searchWindowMode");
  const save = document.getElementById("save");
  const status = document.getElementById("status");
  const showStatus = (message, error) => {
    status.textContent = t(message);
    status.classList.toggle("error", Boolean(error));
    status.title = error?.message || "";
  };

  if (new URLSearchParams(location.search).get("popup") === "1") {
    document.body.classList.add("popup-options");
    document.getElementById("backLink").hidden = false;
  }

  try {
    const stored = await chrome.storage.sync.get({
      serverUrl: DEFAULT_URL,
      searchWindowMode: "offscreen",
    });
    input.value = stored.serverUrl;
    searchWindowMode.value = stored.searchWindowMode;
    save.disabled = false;
  } catch (error) {
    showStatus("settingsLoadError", error);
    return;
  }

  document.getElementById("settingsForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const url = input.value.trim().replace(/\/+$/, "") || DEFAULT_URL;
    save.disabled = true;
    try {
      await chrome.storage.sync.set({
        serverUrl: url,
        searchWindowMode: searchWindowMode.value,
      });
      input.value = url;
      showStatus("saved");
    } catch (error) {
      showStatus("settingsSaveError", error);
    } finally {
      save.disabled = false;
    }
  });
});
