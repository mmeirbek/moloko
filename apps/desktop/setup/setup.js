// The first-run page: the only page with access to `setup_info` and `save_server`
// (src-tauri/capabilities/setup.json).
const invoke = window.__TAURI__.core.invoke;
const form = document.getElementById("form");
const input = document.getElementById("url");
const error = document.getElementById("error");

invoke("setup_info").then((info) => {
  input.value = info.server;
  input.focus();
  input.select();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  error.hidden = true;
  const button = form.querySelector("button");
  button.disabled = true;
  try {
    await invoke("save_server", { url: input.value });
  } catch (message) {
    error.textContent = String(message);
    error.hidden = false;
  } finally {
    button.disabled = false;
  }
});
