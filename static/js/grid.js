// Edit as grid, on the Business Book. It works like NimOps' grid:
//
// - Each row saves on its own (its Save button, or Ctrl+Enter), and shows Saved
//   only once the platform has stored it. "Save all changed rows" saves them one by one.
// - "Add row" adds a new operation. Pasting rows from Excel fills many boxes, adding rows as needed.
// - Arrows, Tab and Enter move between boxes. Escape undoes a box.
// - Changed boxes are coloured, needed charges still empty are shaded, and the charges
//   total and the record status (complete, or how many are missing) follow what is typed.
// - Leaving the page with unsaved rows asks first.

const gridForm = document.querySelector("[data-grid]");

if (gridForm) {
  const body = gridForm.querySelector("[data-grid-body]");
  const blankRow = gridForm.querySelector("[data-blank-row]");
  const rowCount = gridForm.querySelector("[data-grid-rows]");
  const counter = gridForm.querySelector("[data-grid-count]");
  const addButton = gridForm.querySelector("[data-add-row]");
  const saveUrl = gridForm.dataset.saveUrl;
  const token = gridForm.querySelector("[name=csrfmiddlewaretoken]").value;

  addButton.hidden = false;

  // ---------- Finding rows and boxes ----------

  function allRows() {
    return Array.from(body.querySelectorAll("tr[data-row]"));
  }

  // The boxes people type in, from left to right
  function boxesIn(row) {
    return Array.from(row.querySelectorAll("[data-field]"));
  }

  function isChanged(box) {
    if (box.tagName === "SELECT") {
      return Array.from(box.options).some(function (option) {
        return option.selected !== option.defaultSelected;
      });
    }
    return box.value !== box.defaultValue;
  }

  // A row sent before without JavaScript, and refused, counts as changed so it is sent again
  function rowIsChanged(row) {
    return row.hasAttribute("data-sent") || boxesIn(row).some(isChanged);
  }

  // ---------- Showing the state of each row ----------

  // Like the money filter on the server: 12,500 with a small raised .50,
  // and SSP without cents (25,000) unless it really has a fraction
  function money(amount, currency) {
    let text = amount.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    if (currency === "SSP" && text.endsWith(".00")) text = text.slice(0, -3);
    const point = text.lastIndexOf(".");
    if (point < 0) return '<span class="money">' + text + "</span>";
    return '<span class="money">' + text.slice(0, point) + '<span class="cents">' + text.slice(point) + "</span></span>";
  }

  function readNumber(text) {
    const number = parseFloat(text);
    return isNaN(number) ? 0 : number;
  }

  function showState(row, state, words) {
    const box = row.querySelector("[data-row-state]");
    box.dataset.state = state;
    box.textContent = words;
  }

  function updateRow(row) {
    let missing = 0;
    boxesIn(row).forEach(function (box) {
      box.parentElement.classList.toggle("cell-changed", isChanged(box));
      if (box.dataset.required === "1") {
        const empty = box.value.trim() === "";
        box.classList.toggle("needs-value", empty);
        if (empty) missing += 1;
      }
    });

    // Charges total: the dated entries (not in the grid) plus the boxes in that currency
    row.querySelectorAll("[data-total]").forEach(function (cell) {
      let total = readNumber(cell.dataset.dated);
      row.querySelectorAll('[data-currency="' + cell.dataset.total + '"]').forEach(function (box) {
        total += readNumber(box.value);
      });
      cell.innerHTML = money(total, cell.dataset.total); // only digits and commas, made here, so safe as HTML
    });
    row.querySelector("[data-record]").textContent = missing ? missing + " missing" : "Complete";

    const changed = rowIsChanged(row);
    row.classList.toggle("changed", changed);
    row.querySelector("[data-save-row]").hidden = !changed;
  }

  function updateCounter() {
    const rows = allRows();
    const unsaved = rows.filter(rowIsChanged).length;
    rowCount.textContent = rows.length + " row" + (rows.length === 1 ? "" : "s");
    counter.textContent = unsaved ? unsaved + " row" + (unsaved === 1 ? "" : "s") + " not saved yet" : "No unsaved changes";
    return unsaved;
  }

  function updateAll() {
    allRows().forEach(updateRow);
    updateCounter();
  }

  gridForm.addEventListener("input", function (event) {
    const row = event.target.closest("tr[data-row]");
    if (!row) return;
    // A row that said Saved or Not saved is being changed again
    if (row.querySelector("[data-row-state]").dataset.state !== "saving") showState(row, "", "");
    updateRow(row);
    updateCounter();
  });
  gridForm.addEventListener("change", function (event) {
    const row = event.target.closest("tr[data-row]");
    if (row) updateRow(row);
    updateCounter();
  });

  // ---------- Adding rows ----------

  function addRow() {
    const row = blankRow.content.querySelector("tr").cloneNode(true);
    // The copy must not clash with other rows, and is only sent by this script
    row.querySelectorAll("[name], [id]").forEach(function (box) {
      box.removeAttribute("name");
      box.removeAttribute("id");
    });
    body.append(row);
    updateRow(row);
    updateCounter();
    return row;
  }

  addButton.addEventListener("click", function () {
    const row = addRow();
    row.querySelector('[data-field="truck_number"]').focus();
  });

  // ---------- Saving ----------

  function clearProblems(row) {
    row.classList.remove("has-problem");
    row.querySelectorAll(".cell-problem").forEach(function (cell) {
      cell.classList.remove("cell-problem");
    });
    const next = row.nextElementSibling;
    if (next && next.classList.contains("grid-problems")) next.remove();
  }

  function showProblems(row, problems, boxNames) {
    clearProblems(row);
    row.classList.add("has-problem");
    (boxNames || []).forEach(function (name) {
      const box = row.querySelector('[data-field="' + name + '"]');
      if (box) box.parentElement.classList.add("cell-problem");
    });
    const line = document.createElement("tr");
    line.className = "grid-problems";
    const cell = document.createElement("td");
    cell.colSpan = row.children.length;
    const text = document.createElement("div");
    text.className = "grid-problem-text";
    text.textContent = problems.join(" ");
    cell.append(text);
    line.append(cell);
    row.after(line);
  }

  // After a save, what is in the boxes becomes the new starting point for Escape and for "changed"
  function acceptValues(row) {
    boxesIn(row).forEach(function (box) {
      if (box.tagName === "SELECT") {
        Array.from(box.options).forEach(function (option) {
          option.defaultSelected = option.selected;
        });
      } else {
        box.defaultValue = box.value;
      }
    });
    row.removeAttribute("data-sent");
  }

  async function saveRow(row) {
    if (!rowIsChanged(row)) return true;
    const saveButton = row.querySelector("[data-save-row]");
    saveButton.disabled = true;
    showState(row, "saving", "Saving");

    const data = new FormData();
    data.append("csrfmiddlewaretoken", token);
    data.append("operation", row.dataset.pk || "");
    data.append("seen", row.dataset.seen || "");
    boxesIn(row).forEach(function (box) {
      data.append(box.dataset.field, box.value);
    });

    let answer = null;
    try {
      const response = await fetch(saveUrl, {
        method: "POST",
        body: data,
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin",
      });
      try {
        answer = await response.json();
      } catch (error) {
        answer = { saved: false, problems: ["This row could not be saved. Reload the page, and sign in again if asked."] };
      }
    } catch (error) {
      answer = { saved: false, problems: ["The connection dropped, so this row is not saved yet. Press Save again when the signal is back."] };
    }

    saveButton.disabled = false;
    if (!answer.saved) {
      showProblems(row, answer.problems || [], answer.boxes);
      showState(row, "failed", "Not saved");
      updateCounter();
      return false;
    }

    // Saved: show the reference, and the values as the platform tidied them
    row.dataset.pk = answer.pk;
    row.dataset.seen = answer.seen;
    const link = document.createElement("a");
    link.href = answer.url;
    link.textContent = answer.reference;
    row.querySelector("[data-reference]").replaceChildren(link);
    Object.keys(answer.values).forEach(function (name) {
      const box = row.querySelector('[data-field="' + name + '"]');
      if (box) box.value = answer.values[name];
    });
    acceptValues(row);
    clearProblems(row);
    updateRow(row);
    showState(row, "saved", "Saved");
    updateCounter();
    return true;
  }

  gridForm.addEventListener("click", function (event) {
    const button = event.target.closest("[data-save-row]");
    if (button) saveRow(button.closest("tr[data-row]"));
  });

  // "Save all changed rows" saves them one after another, each on its own
  gridForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    const waiting = allRows().filter(rowIsChanged);
    if (!waiting.length) {
      counter.textContent = "No unsaved changes";
      return;
    }
    let refused = 0;
    for (const row of waiting) {
      if (!(await saveRow(row))) refused += 1;
    }
    if (refused) {
      counter.textContent = refused + " row" + (refused === 1 ? " was" : "s were") + " not saved. See the red lines.";
    }
  });

  // ---------- Moving with the keyboard ----------

  function moveTo(row, cellIndex) {
    if (!row) return;
    const cell = row.children[cellIndex];
    const box = cell && cell.querySelector("[data-field]");
    if (box) {
      box.focus();
      if (box.select && box.type !== "date") box.select();
    }
  }

  // The next box to the left or right in the same row, skipping the cells with figures
  function moveAcross(row, cellIndex, step) {
    const cells = Array.from(row.children);
    for (let index = cellIndex + step; index >= 0 && index < cells.length; index += step) {
      if (cells[index].querySelector("[data-field]")) {
        moveTo(row, index);
        return;
      }
    }
  }

  // Left and right only leave a text box when the cursor is already at its start or end
  function atEdge(box, step) {
    let start = null;
    try {
      start = box.selectionStart;
    } catch (error) {}
    if (start === null || start === undefined) return true; // number boxes do not tell
    if (box.selectionEnd !== start) return false;
    return step < 0 ? start === 0 : start === box.value.length;
  }

  gridForm.addEventListener("keydown", function (event) {
    const box = event.target;
    if (!box.dataset || !box.dataset.field) return;
    const cell = box.closest("td");
    const row = box.closest("tr[data-row]");
    const rows = allRows();
    const cellIndex = Array.from(row.children).indexOf(cell);
    const rowIndex = rows.indexOf(row);
    const isDate = box.type === "date";
    const isSelect = box.tagName === "SELECT";

    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      saveRow(row);
    } else if (event.key === "Enter") {
      // Enter would send the whole form; in the grid it moves down (Shift+Enter moves up)
      event.preventDefault();
      moveTo(rows[rowIndex + (event.shiftKey ? -1 : 1)], cellIndex);
    } else if (event.key === "Escape") {
      event.preventDefault();
      if (isSelect) {
        Array.from(box.options).forEach(function (option) {
          option.selected = option.defaultSelected;
        });
      } else {
        box.value = box.defaultValue;
      }
      updateRow(row);
      updateCounter();
    } else if ((event.key === "ArrowDown" || event.key === "ArrowUp") && !isDate && !isSelect) {
      // In number boxes the arrows would otherwise change the amount by 1
      event.preventDefault();
      moveTo(rows[rowIndex + (event.key === "ArrowDown" ? 1 : -1)], cellIndex);
    } else if ((event.key === "ArrowLeft" || event.key === "ArrowRight") && !isDate) {
      const step = event.key === "ArrowLeft" ? -1 : 1;
      if (isSelect || atEdge(box, step)) {
        event.preventDefault();
        moveAcross(row, cellIndex, step);
      }
    }
  });

  // ---------- Pasting from Excel ----------

  const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];

  // Dates from Excel, day first as in South Sudan: 4/12/2026, 04-12-2026, 4 Dec 2026, or 2026-12-04
  function readDate(text) {
    const two = function (number) {
      return String(number).padStart(2, "0");
    };
    const fullYear = function (year) {
      return year.length === 2 ? "20" + year : year;
    };
    let found = text.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/);
    if (found) return found[1] + "-" + two(found[2]) + "-" + two(found[3]);
    found = text.match(/^(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{2,4})$/);
    if (found) return fullYear(found[3]) + "-" + two(found[2]) + "-" + two(found[1]);
    found = text.match(/^(\d{1,2})[\s\-]+([A-Za-z]{3})[A-Za-z]*[\s\-,]+(\d{2,4})$/);
    if (found && MONTHS.indexOf(found[2].toLowerCase()) >= 0) {
      return fullYear(found[3]) + "-" + two(MONTHS.indexOf(found[2].toLowerCase()) + 1) + "-" + two(found[1]);
    }
    return "";
  }

  // Puts one pasted value in a box, in the form that box needs
  function fillBox(box, text) {
    const value = text.trim();
    box.parentElement.classList.remove("cell-problem");
    if (box.tagName === "SELECT") {
      const wanted = value.toLowerCase().replace(/_/g, " ");
      const option = Array.from(box.options).find(function (choice) {
        return choice.value.toLowerCase().replace(/_/g, " ") === wanted || choice.textContent.trim().toLowerCase() === wanted;
      });
      if (option) box.value = option.value;
      else if (value) box.parentElement.classList.add("cell-problem");
    } else if (box.type === "date") {
      box.value = readDate(value);
      if (value && !box.value) box.parentElement.classList.add("cell-problem");
    } else if (box.type === "number") {
      // "25,000.00" becomes 25000.00, and a dash for nothing becomes empty
      const number = value.replace(/[,\s]/g, "");
      box.value = number === "-" ? "" : number;
    } else {
      box.value = value;
    }
  }

  gridForm.addEventListener("paste", function (event) {
    const box = event.target;
    if (!box.dataset || !box.dataset.field) return;
    const text = (event.clipboardData || window.clipboardData).getData("text");
    // One value pastes as usual. Several (from Excel, split by tabs and lines) fill the grid.
    if (!/[\t\n]/.test(text.replace(/\r?\n$/, ""))) return;
    event.preventDefault();

    const lines = text.replace(/\r/g, "").replace(/\n$/, "").split("\n");
    const firstRow = box.closest("tr[data-row]");
    const firstColumn = boxesIn(firstRow).indexOf(box);
    let row = firstRow;

    lines.forEach(function (line, lineNumber) {
      if (lineNumber > 0) {
        // The next row down, or a new one at the bottom
        let next = row.nextElementSibling;
        while (next && !next.hasAttribute("data-row")) next = next.nextElementSibling;
        row = next || addRow();
      }
      const boxes = boxesIn(row);
      line.split("\t").forEach(function (value, column) {
        const target = boxes[firstColumn + column];
        if (target) fillBox(target, value);
      });
      updateRow(row);
    });
    updateCounter();
  });

  // ---------- Leaving the page ----------

  window.addEventListener("beforeunload", function (event) {
    if (updateCounter() > 0) {
      event.preventDefault();
      event.returnValue = "";
    }
  });

  updateAll();
}
