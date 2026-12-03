// Small helpers used across the platform. No libraries needed.

// Open and close the menu on phones
const menuButton = document.querySelector(".menu-button");
const rail = document.querySelector(".rail");

if (menuButton && rail) {
  menuButton.addEventListener("click", function () {
    const isOpen = rail.classList.toggle("open");
    // The CSS swaps the menu icon for a close icon when this is "true"
    menuButton.setAttribute("aria-expanded", isOpen);
  });
}

// Copy buttons: <button data-copy="#some-input">Copy</button>
document.querySelectorAll("[data-copy]").forEach(function (button) {
  button.addEventListener("click", async function () {
    const input = document.querySelector(button.dataset.copy);
    const label = button.querySelector(".label");
    try {
      await navigator.clipboard.writeText(input.value);
      label.textContent = "Copied";
    } catch (error) {
      // Some browsers block the clipboard. Select the text so it can be copied by hand.
      input.select();
      label.textContent = "Press Ctrl+C";
    }
  });
});

// Ask before actions that are hard to undo: <form data-confirm="Cancel this invitation?">
document.querySelectorAll("form[data-confirm]").forEach(function (form) {
  form.addEventListener("submit", function (event) {
    if (!window.confirm(form.dataset.confirm)) {
      event.preventDefault();
    }
  });
});
