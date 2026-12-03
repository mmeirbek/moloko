// The app's own pages (first run, "no connection"). They talk to the native MolokoShell plugin
// (apps/mobile/{android,ios}): read and save the server address. Everything else is the server.
(function () {
  function call(method, options) {
    const cap = window.Capacitor;
    if (!cap || typeof cap.nativePromise !== "function") {
      return Promise.reject(new Error("Нет связи с приложением"));
    }
    return cap.nativePromise("MolokoShell", method, options || {});
  }

  // A plugin rejection carries `message`; anything else is shown as text.
  function messageOf(error) {
    return (error && error.message) || String(error);
  }

  async function startPage() {
    const setup = new URLSearchParams(location.search).has("setup");
    const info = await call("getServer").catch(() => ({}));
    if (!setup && info.start) {
      location.replace(info.start);
      return;
    }
    const main = document.getElementById("setup");
    const form = document.getElementById("form");
    const input = document.getElementById("url");
    const error = document.getElementById("error");
    input.value = info.server || info.suggested || "";
    main.hidden = false;

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      error.hidden = true;
      const button = form.querySelector("button");
      button.disabled = true;
      try {
        const saved = await call("saveServer", { url: input.value });
        location.replace(saved.start || saved.server);
      } catch (e) {
        error.textContent = messageOf(e);
        error.hidden = false;
        button.disabled = false;
      }
    });
  }

  async function offlinePage() {
    const info = await call("getServer").catch(() => ({}));
    document.getElementById("server").textContent = info.server || "";
    document.getElementById("retry").addEventListener("click", () => {
      location.replace(info.server ? info.server : "index.html?setup=1");
    });
  }

  window.molokoPages = { startPage, offlinePage };
})();
