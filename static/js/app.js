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

// Make the side menu smaller, leaving only the icons. The choice is saved in this browser.
const collapseButton = document.querySelector(".collapse-button");

if (collapseButton) {
  const page = document.documentElement;
  const menuItems = document.querySelectorAll(".nav a, .rail-bottom button");

  function showMenu(small) {
    page.classList.toggle("menu-small", small);
    const words = small ? "Show the full menu" : "Make the menu smaller";
    collapseButton.setAttribute("aria-pressed", small);
    collapseButton.setAttribute("aria-label", words);
    collapseButton.title = words;
    // With only icons showing, hovering an icon shows its name
    menuItems.forEach(function (item) {
      if (small) {
        item.title = item.textContent.trim();
      } else {
        item.removeAttribute("title");
      }
    });
  }

  showMenu(page.classList.contains("menu-small"));

  collapseButton.addEventListener("click", function () {
    const small = !page.classList.contains("menu-small");
    showMenu(small);
    try {
      localStorage.setItem("menu-small", small ? "yes" : "no");
    } catch (error) {
      // Some private windows block saving. The menu still changes for this page.
    }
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
