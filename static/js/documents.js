// The file picker on the Documents pages.
//
// 1. Lists the chosen files, with a Remove button for each.
// 2. On phones, "Take a picture" and "Scan a document" open the camera.
//    Each new photo is added to the list, so several pages can go in one upload.
//    Photos are made smaller first (they upload faster on mobile data), and
//    "Scan a document" also turns them black and white and brightens the paper.
// 3. While uploading, shows how far it has got. If the platform finds a problem,
//    like a wrong file type, it shows it here and the chosen files stay chosen.

const LONGEST_SIDE = 2400; // pixels: sharp enough to read a printed page

document.querySelectorAll("[data-file-picker]").forEach(setUpPicker);

function setUpPicker(picker) {
  const form = picker.closest("form");
  const input = picker.querySelector(".file-input");
  const cameraInput = picker.querySelector("[data-camera-input]");
  const cameraButtons = picker.querySelectorAll("[data-camera]");
  const list = picker.querySelector("[data-file-list]");
  const problemsBox = picker.querySelector("[data-upload-problems]");
  const progressBox = picker.querySelector("[data-upload-progress]");
  const maxBytes = Number(picker.dataset.maxMb) * 1024 * 1024;
  const maxFiles = Number(picker.dataset.maxFiles);

  // Old browsers cannot add files to the box from our code. They keep the plain box.
  if (typeof DataTransfer === "undefined") {
    return;
  }

  let chosen = [];
  let cameraMode = "photo";
  const photosTaken = { photo: 0, scan: 0 };

  // ---- Choosing files ----

  input.addEventListener("change", function () {
    // The box forgets earlier choices each time, so we keep our own list
    Array.from(input.files).forEach(addFile);
    showList();
  });

  // Phones and tablets get the camera buttons
  if (window.matchMedia("(pointer: coarse)").matches) {
    cameraButtons.forEach(function (button) {
      button.hidden = false;
      button.addEventListener("click", function () {
        cameraMode = button.dataset.camera;
        cameraInput.value = "";
        cameraInput.click();
      });
    });
  }

  cameraInput.addEventListener("change", async function () {
    const photo = cameraInput.files[0];
    if (!photo) return;
    photosTaken[cameraMode] += 1;
    const word = cameraMode === "scan" ? "Scan" : "Picture";
    try {
      addFile(await preparePhoto(photo, cameraMode === "scan", word + " " + photosTaken[cameraMode] + ".jpg"));
    } catch (error) {
      // If the phone cannot prepare the photo, send it as it is
      addFile(photo);
    }
    showList();
  });

  function addFile(file) {
    const same = chosen.some(function (other) {
      return other.name === file.name && other.size === file.size && other.lastModified === file.lastModified;
    });
    if (!same) chosen.push(file);
  }

  // Shows the list, and puts the files in the real box so the form sends them
  function showList() {
    const box = new DataTransfer();
    chosen.forEach(function (file) {
      box.items.add(file);
    });
    input.files = box.files;

    list.innerHTML = "";
    list.hidden = chosen.length === 0;
    let total = 0;
    let tooBig = 0;

    chosen.forEach(function (file, index) {
      total += file.size;
      if (file.size > maxBytes) tooBig += 1;

      const row = document.createElement("li");
      const number = document.createElement("span");
      number.className = "muted";
      number.textContent = index + 1 + ".";
      const name = document.createElement("span");
      name.className = "file-name";
      name.textContent = file.name;
      const size = document.createElement("span");
      size.className = "muted";
      size.textContent = readableSize(file.size);
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "link-button";
      remove.textContent = "Remove";
      remove.setAttribute("aria-label", "Remove " + file.name);
      remove.addEventListener("click", function () {
        chosen.splice(index, 1);
        showList();
      });
      row.append(number, name, size, remove);
      list.append(row);
    });

    if (chosen.length) {
      const summary = document.createElement("li");
      summary.className = "file-total";
      const words = [chosen.length + " file" + (chosen.length === 1 ? "" : "s") + ", " + readableSize(total) + " in all."];
      if (chosen.length > maxFiles) words.push("Upload up to " + maxFiles + " at a time.");
      if (tooBig) words.push(tooBig + " file" + (tooBig === 1 ? " is" : "s are") + " over " + picker.dataset.maxMb + " MB.");
      summary.textContent = words.join(" ");
      summary.classList.toggle("too-much", chosen.length > maxFiles || tooBig > 0);
      list.append(summary);
    }
  }

  // ---- Sending the form, with progress ----

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    const button = form.querySelector("button[type=submit]");
    const label = button.textContent;
    const percent = progressBox.querySelector("span");
    const bar = progressBox.querySelector("progress");

    problemsBox.hidden = true;
    progressBox.hidden = false;
    bar.value = 0;
    percent.textContent = "Starting the upload";
    button.disabled = true;
    button.textContent = "Uploading";

    const request = new XMLHttpRequest();
    request.open("POST", form.action || window.location.href);
    request.setRequestHeader("X-Requested-With", "XMLHttpRequest");

    request.upload.addEventListener("progress", function (step) {
      if (!step.lengthComputable) return;
      const done = Math.round((step.loaded / step.total) * 100);
      bar.value = done;
      percent.textContent = done < 100 ? "Uploading, " + done + "%" : "Saving";
    });

    request.addEventListener("load", function () {
      let answer = {};
      try {
        answer = JSON.parse(request.responseText);
      } catch (error) {}

      if (request.status === 200 && answer.next) {
        window.location.href = answer.next;
        return;
      }
      const problems = answer.problems || ["The upload did not go through. Please try again."];
      finish(problems);
    });

    request.addEventListener("error", function () {
      finish(["The connection dropped before the upload finished. Your files are still chosen. Press the button again when the signal is back."]);
    });

    request.send(new FormData(form));

    function finish(problems) {
      progressBox.hidden = true;
      button.disabled = false;
      button.textContent = label;
      problemsBox.innerHTML = "";
      problems.forEach(function (problem) {
        const line = document.createElement("p");
        line.textContent = problem;
        problemsBox.append(line);
      });
      problemsBox.hidden = false;
    }
  });
}

// Makes a phone photo smaller and, for a scan, black and white with bright paper.
// Gives back a new JPG file.
async function preparePhoto(file, asScan, name) {
  const image = await loadImage(file);
  const scale = Math.min(1, LONGEST_SIDE / Math.max(image.naturalWidth, image.naturalHeight));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.naturalWidth * scale);
  canvas.height = Math.round(image.naturalHeight * scale);
  const drawing = canvas.getContext("2d");
  drawing.drawImage(image, 0, 0, canvas.width, canvas.height);

  if (asScan) makeScanLook(drawing, canvas.width, canvas.height);

  const blob = await new Promise(function (resolve, reject) {
    canvas.toBlob(function (result) {
      result ? resolve(result) : reject(new Error("Could not make the photo"));
    }, "image/jpeg", asScan ? 0.8 : 0.85);
  });
  return new File([blob], name, { type: "image/jpeg", lastModified: Date.now() });
}

function loadImage(file) {
  return new Promise(function (resolve, reject) {
    const image = new Image();
    const address = URL.createObjectURL(file);
    image.onload = function () {
      URL.revokeObjectURL(address);
      resolve(image);
    };
    image.onerror = function () {
      URL.revokeObjectURL(address);
      reject(new Error("Could not read the photo"));
    };
    image.src = address;
  });
}

// Grey, then stretched so the darkest ink is black and the paper is white.
// Like the "auto levels" button in a photo editor.
function makeScanLook(drawing, width, height) {
  const picture = drawing.getImageData(0, 0, width, height);
  const pixels = picture.data;
  const counts = new Array(256).fill(0);

  // First pass: turn each pixel grey and count how many of each shade there are
  for (let i = 0; i < pixels.length; i += 4) {
    const grey = Math.round(pixels[i] * 0.299 + pixels[i + 1] * 0.587 + pixels[i + 2] * 0.114);
    pixels[i] = grey;
    counts[grey] += 1;
  }

  // The ink is around the darkest 2%, the paper around the lightest 40%
  const all = width * height;
  const ink = shadeAt(counts, all * 0.02);
  const paper = Math.max(ink + 1, shadeAt(counts, all * 0.6));

  // Second pass: stretch the shades between ink and paper over black to white
  for (let i = 0; i < pixels.length; i += 4) {
    let shade = ((pixels[i] - ink) * 255) / (paper - ink);
    shade = Math.max(0, Math.min(255, shade));
    pixels[i] = pixels[i + 1] = pixels[i + 2] = shade;
  }
  drawing.putImageData(picture, 0, 0);
}

// The shade below which this many pixels fall
function shadeAt(counts, howMany) {
  let seen = 0;
  for (let shade = 0; shade < 256; shade += 1) {
    seen += counts[shade];
    if (seen >= howMany) return shade;
  }
  return 255;
}

function readableSize(bytes) {
  if (bytes < 1024 * 1024) return Math.max(1, Math.round(bytes / 1024)) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}
