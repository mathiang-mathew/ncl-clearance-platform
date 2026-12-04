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
  const menuItems = document.querySelectorAll(".nav a");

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

// Fold and unfold the menu groups (Business, Money, Team, Settings).
// The closed ones are saved in this browser as names, like "money team".
const menuGroups = document.querySelectorAll(".nav-group");

if (menuGroups.length) {
  let closedGroups = [];
  try {
    closedGroups = (localStorage.getItem("menu-closed") || "").split(" ").filter(Boolean);
  } catch (error) {}

  function saveClosedGroups() {
    try {
      localStorage.setItem("menu-closed", closedGroups.join(" "));
    } catch (error) {}
  }

  function showGroup(group, open) {
    group.classList.toggle("closed", !open);
    group.querySelector(".nav-label").setAttribute("aria-expanded", open);
  }

  menuGroups.forEach(function (group) {
    const name = group.dataset.group;

    // The group with the page you are on always opens, so you can see where you are
    if (group.querySelector("a.here")) {
      closedGroups = closedGroups.filter(function (closed) { return closed !== name; });
    }
    showGroup(group, !closedGroups.includes(name));

    // The early classes on <html> (see base.html) have done their job
    document.documentElement.classList.remove("closed-" + name);

    group.querySelector(".nav-label").addEventListener("click", function () {
      const open = group.classList.contains("closed");
      showGroup(group, open);
      closedGroups = closedGroups.filter(function (closed) { return closed !== name; });
      if (!open) {
        closedGroups.push(name);
      }
      saveClosedGroups();
    });
  });

  saveClosedGroups();
}

// Operation form: a running total of the charge boxes, and how many needed ones are still empty
document.querySelectorAll("[data-charge-group]").forEach(function (group) {
  const boxes = group.querySelectorAll("input");
  const total = group.querySelector("[data-total]");
  const missing = group.querySelector("[data-missing]");

  function update() {
    let sum = 0;
    let empty = 0;
    boxes.forEach(function (box) {
      if (box.value.trim() === "") {
        if (box.dataset.required === "1") {
          empty += 1;
        }
        return;
      }
      const value = parseFloat(box.value);
      if (!isNaN(value)) {
        sum += value;
      }
    });
    total.textContent = sum.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    missing.textContent = empty
      ? empty + " needed charge" + (empty === 1 ? " is" : "s are") + " still empty."
      : "All needed charges are filled in.";
  }

  boxes.forEach(function (box) {
    box.addEventListener("input", update);
  });
  update();
});

// Print buttons, like the one on a consignee's statement
document.querySelectorAll("[data-print]").forEach(function (button) {
  button.addEventListener("click", function () {
    window.print();
  });
});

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

// A "Show" button inside every password box, so people can check what they typed,
// which matters most on a phone keyboard
document.querySelectorAll(".field input[type=password]").forEach(function (box) {
  const holder = document.createElement("div");
  holder.className = "password-box";
  box.parentNode.insertBefore(holder, box);
  holder.append(box);

  const button = document.createElement("button");
  button.type = "button";
  button.className = "show-password";
  button.textContent = "Show";
  button.setAttribute("aria-label", "Show password");
  holder.append(button);

  button.addEventListener("click", function () {
    const showing = box.type === "text";
    box.type = showing ? "password" : "text";
    button.textContent = showing ? "Show" : "Hide";
    button.setAttribute("aria-label", showing ? "Show password" : "Hide password");
  });
});

// The top bar: press / anywhere to jump to "Find a truck", unless already typing
const findTruck = document.getElementById("find-truck");

if (findTruck) {
  document.addEventListener("keydown", function (event) {
    const typing = event.target.closest("input, textarea, select, [contenteditable]");
    if (event.key === "/" && !typing && !event.ctrlKey && !event.metaKey) {
      event.preventDefault();
      findTruck.focus();
    }
  });
}

// The "New" menu closes when you click anywhere else, or press Escape
const newMenu = document.querySelector(".new-menu");

if (newMenu) {
  document.addEventListener("click", function (event) {
    if (newMenu.open && !newMenu.contains(event.target)) newMenu.open = false;
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && newMenu.open) {
      newMenu.open = false;
      newMenu.querySelector("summary").focus();
    }
  });
}
