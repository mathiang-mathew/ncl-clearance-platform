// Edit as grid, on the Business Book.
//
// 1. Changed boxes and rows are coloured, and the bar at the bottom counts them.
// 2. Enter and the up and down arrows move along a column, like a spreadsheet.
// 3. Needed charges that are still empty are shaded.
// 4. Saving sends only the changed rows, so other people's work on other trucks is left alone.
// 5. Leaving the page with unsaved changes asks first.

const gridForm = document.querySelector("[data-grid]");

if (gridForm) {
  const rows = Array.from(gridForm.querySelectorAll("[data-row]"));
  const counter = gridForm.querySelector("[data-grid-count]");
  const undoButton = gridForm.querySelector("[data-grid-undo]");
  let saving = false;

  // The boxes people type in: everything except the hidden ones
  function boxesIn(row) {
    return Array.from(row.querySelectorAll("input:not([type=hidden]), select"));
  }

  function isChanged(box) {
    if (box.tagName === "SELECT") {
      return Array.from(box.options).some(function (option) {
        return option.selected !== option.defaultSelected;
      });
    }
    return box.value !== box.defaultValue;
  }

  // Rows sent before with a problem count as changed, so they are sent again
  function rowIsChanged(row) {
    return row.hasAttribute("data-sent") || boxesIn(row).some(isChanged);
  }

  function markEmptyNeeded(box) {
    if (box.dataset.required === "1") {
      box.classList.toggle("needs-value", box.value.trim() === "");
    }
  }

  function update() {
    let changedRows = 0;
    rows.forEach(function (row) {
      boxesIn(row).forEach(function (box) {
        box.parentElement.classList.toggle("cell-changed", isChanged(box));
        markEmptyNeeded(box);
      });
      const changed = rowIsChanged(row);
      row.classList.toggle("changed", changed);
      if (changed) changedRows += 1;
    });

    if (changedRows === 0) {
      counter.textContent = "No changes yet.";
    } else {
      counter.textContent = changedRows + " operation" + (changedRows === 1 ? "" : "s") + " changed, not saved yet.";
    }
    undoButton.disabled = changedRows === 0;
    return changedRows;
  }

  gridForm.addEventListener("input", update);
  gridForm.addEventListener("change", update);

  undoButton.addEventListener("click", function () {
    // After a save with problems, the boxes hold what was typed, not what is saved,
    // so the page is opened again to show the saved values
    const sentBefore = rows.some(function (row) {
      return row.hasAttribute("data-sent");
    });
    if (sentBefore) {
      saving = true; // no need to ask "leave this page?": undoing is what was asked
      window.location.assign(window.location.href);
      return;
    }
    gridForm.reset();
    update();
  });

  // Moving along a column with Enter and the arrows
  gridForm.addEventListener("keydown", function (event) {
    const box = event.target;
    const cell = box.closest("td");
    if (!cell) return;

    let step = 0;
    if (event.key === "Enter") {
      step = event.shiftKey ? -1 : 1;
    } else if ((event.key === "ArrowDown" || event.key === "ArrowUp") && (box.type === "text" || box.type === "number")) {
      // In number boxes the arrows would otherwise change the amount by 1
      step = event.key === "ArrowDown" ? 1 : -1;
    }
    if (!step) return;

    // Enter would send the form; in the grid it moves down instead
    event.preventDefault();
    const row = cell.parentElement;
    const index = Array.from(row.children).indexOf(cell);
    const position = rows.indexOf(row) + step;
    if (position < 0 || position >= rows.length) return;
    const target = rows[position].children[index].querySelector("input, select");
    if (target) {
      target.focus();
      if (target.select) target.select();
    }
  });

  // Send only the changed rows: switched-off boxes are not sent
  gridForm.addEventListener("submit", function (event) {
    if (update() === 0) {
      event.preventDefault();
      counter.textContent = "There are no changes to save.";
      return;
    }
    rows.forEach(function (row) {
      if (!rowIsChanged(row)) {
        row.querySelectorAll("input, select").forEach(function (box) {
          box.disabled = true;
        });
      }
    });
    saving = true;
  });

  // If the page comes back from the browser's memory (the back button), switch the boxes on again
  window.addEventListener("pageshow", function () {
    gridForm.querySelectorAll(":disabled").forEach(function (box) {
      if (box !== undoButton) box.disabled = false;
    });
    saving = false;
    update();
  });

  window.addEventListener("beforeunload", function (event) {
    if (!saving && update() > 0) {
      event.preventDefault();
      event.returnValue = "";
    }
  });

  update();
}
