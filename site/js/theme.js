// Runs before the first paint, so that a visitor who chose light or dark never sees the other one flash.
try {
  const chosen = localStorage.getItem('theme');
  if (chosen) document.documentElement.dataset.theme = chosen;
} catch {
  // storage can be blocked; the system's setting is used then
}
