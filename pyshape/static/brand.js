"use strict";

// The pySHAPE title in the banner opens a small menu with links to the GitHub
// pages; the links open in a new tab so that the analysis is never disturbed.
(() => {
  const button = document.querySelector("button.brand");
  const menu = document.getElementById("brand-menu");
  if (!button || !menu) return;

  function setOpen(open) {
    menu.hidden = !open;
    button.setAttribute("aria-expanded", String(open));
  }

  button.addEventListener("click", (event) => {
    event.stopPropagation();
    setOpen(menu.hidden);
  });
  document.addEventListener("click", (event) => {
    if (!menu.contains(event.target)) setOpen(false);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !menu.hidden) {
      setOpen(false);
      button.focus();
    }
  });
})();
