const help = document.querySelector(".help");
const dialog = document.querySelector("dialog");
help.addEventListener("click", () => dialog.showModal());
dialog.addEventListener("click", event => {
  if (event.target !== dialog) return;
  const rect = dialog.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right ||
      event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
});

document.addEventListener("keydown", event => {
  if (dialog.open || event.altKey || event.ctrlKey || event.metaKey || event.repeat ||
      event.target.closest("input, textarea, select, [contenteditable]")) return;
  const key = event.key.toUpperCase();
  const index = "ABCD".indexOf(key);
  const choice = index >= 0 ? index : "1234".indexOf(key);
  if (choice >= 0) document.querySelectorAll(".option")[choice]?.click();
});
