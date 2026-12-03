"use strict";

// File and folder inputs show the browser's own button ("Choose Files", or its
// translation), whose text cannot be changed and which looks different for files and
// folders. Every <input type="file"> gets instead the same kind of button, "Choose
// folder", "Choose files" or "Choose file", and the current selection next to it. The
// input keeps its id, events and disabled and hidden states, so the page scripts are
// unchanged, and its label still opens the dialogue.
for (const input of document.querySelectorAll("input[type=file]")) {
  const folder = input.hasAttribute("webkitdirectory");
  const none = folder ? "No folder chosen" : input.multiple ? "No files chosen" : "No file chosen";
  const row = document.createElement("div");
  row.className = "file-picker";
  const button = document.createElement("button");
  button.type = "button";
  button.className = "small secondary";
  button.textContent = folder ? "Choose folder" : input.multiple ? "Choose files" : "Choose file";
  const name = document.createElement("span");
  name.className = "hint";
  name.textContent = none;
  input.after(row);
  row.append(button, name);
  input.classList.add("visually-hidden");
  input.tabIndex = -1;
  button.addEventListener("click", () => input.click());

  const show = () => {
    const files = [...input.files];
    if (!files.length) {
      name.textContent = none;
    } else if (folder) {
      const top = (files[0].webkitRelativePath || "").split("/")[0] || "Folder";
      name.textContent = `${top} (${files.length} file${files.length > 1 ? "s" : ""})`;
    } else {
      name.textContent = files.length === 1 ? files[0].name : `${files.length} files`;
    }
  };
  input.addEventListener("change", show);
  // A page clears the input (value = "") when the other input is used: show that too.
  const value = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
  Object.defineProperty(input, "value", {
    get() { return value.get.call(this); },
    set(text) {
      value.set.call(this, text);
      show();
    },
  });
  // Follow the input's disabled and hidden states, which the pages set (the Scan page
  // hides its folder input when it uses its own folder button).
  const sync = () => {
    button.disabled = input.disabled;
    row.hidden = input.hidden;
  };
  new MutationObserver(sync).observe(input, { attributes: true, attributeFilter: ["disabled", "hidden"] });
  sync();
}
