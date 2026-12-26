// Shows the installed version and pending updates. Only the desktop app fires
// "pywebviewready", so this stays hidden in a normal browser.
window.addEventListener("pywebviewready", () => {
  const box = document.getElementById("app-version");
  const label = box.querySelector("span");
  const button = box.querySelector("button");

  async function refresh() {
    const { version, ready, error } = await window.pywebview.api.status();
    label.textContent = version ? `Version ${version}` : "Development version";
    if (error && !ready) label.textContent += " · update check failed";
    label.title = error || "";
    button.hidden = !ready;
    button.textContent = `Restart to update to ${ready}`;
    box.hidden = false;
  }

  button.onclick = () => {
    if (confirm("Restart Mandate to update? Your current campaign will be lost. If you keep playing, the update installs when you close the app."))
      window.pywebview.api.restart_to_update();
  };
  refresh();
  setInterval(refresh, 10000);
});
