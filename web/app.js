/* روشتي — صفحة واحدة. تجهيز الصورة وفحص الوضوء في المتصفح قبل أي استدعاء API. */

const MAX_MB = 10;
const MAX_SIDE = 1600;
const JPEG_QUALITY = 0.85;

// نفس حدود الفحص اللي في الباك اند (القسم 3). نقطة بداية تتظبط على مجموعة الاختبار.
const QUALITY = {
  blurMin: 90,
  brightnessMin: 60,
  brightnessMax: 210,
  glareMax: 0.04,
  contrastMin: 40,
};

const FIELDS = ["name", "strength", "form", "dose", "frequency", "duration"];
const FIELD_LABELS = {
  name: "الدوا",
  strength: "التركيز",
  form: "الشكل",
  dose: "الجرعة",
  frequency: "عدد المرات",
  duration: "المدة",
};

const state = {
  file: null,
  prepared: null,
  result: null,
};

const $ = (id) => document.getElementById(id);

function show(id, visible = true) {
  $(id).hidden = !visible;
}

/* ---------- تجهيز الصورة ---------- */

async function loadBitmap(file) {
  if ("createImageBitmap" in window) {
    try {
      return await createImageBitmap(file, { imageOrientation: "from-image" });
    } catch (error) {
      /* بعض المتصفحات مش بتقبل الخيار: بنكمل بالمسار التاني */
    }
  }
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    await new Promise((resolve, reject) => {
      image.onload = resolve;
      image.onerror = reject;
      image.src = url;
    });
    return image;
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function prepare(file) {
  const bitmap = await loadBitmap(file);
  const width = bitmap.width || bitmap.naturalWidth;
  const height = bitmap.height || bitmap.naturalHeight;
  const scale = Math.min(1, MAX_SIDE / Math.max(width, height));

  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  const context = canvas.getContext("2d");
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);

  // إعادة الترميز بتمسح كل EXIF (مكان التصوير واسم الجهاز)
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", JPEG_QUALITY));
  return { blob, canvas };
}

function grayscale(canvas, side = 800) {
  const scale = Math.min(1, side / Math.max(canvas.width, canvas.height));
  const small = document.createElement("canvas");
  small.width = Math.max(1, Math.round(canvas.width * scale));
  small.height = Math.max(1, Math.round(canvas.height * scale));
  const context = small.getContext("2d");
  context.drawImage(canvas, 0, 0, small.width, small.height);
  const { data } = context.getImageData(0, 0, small.width, small.height);
  const gray = new Float32Array(small.width * small.height);
  for (let i = 0, p = 0; i < data.length; i += 4, p += 1) {
    gray[p] = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
  }
  return { gray, width: small.width, height: small.height };
}

function laplacianVariance({ gray, width, height }) {
  let sum = 0;
  let sumSquares = 0;
  let count = 0;
  for (let y = 1; y < height - 1; y += 1) {
    for (let x = 1; x < width - 1; x += 1) {
      const i = y * width + x;
      const value = 4 * gray[i] - gray[i - 1] - gray[i + 1] - gray[i - width] - gray[i + width];
      sum += value;
      sumSquares += value * value;
      count += 1;
    }
  }
  if (!count) return 0;
  const mean = sum / count;
  return sumSquares / count - mean * mean;
}

function percentiles(gray, low = 0.05, high = 0.95) {
  const histogram = new Uint32Array(256);
  for (let i = 0; i < gray.length; i += 1) {
    histogram[Math.max(0, Math.min(255, Math.round(gray[i])))] += 1;
  }
  const total = gray.length;
  const pick = (fraction) => {
    let running = 0;
    for (let value = 0; value < 256; value += 1) {
      running += histogram[value];
      if (running >= total * fraction) return value;
    }
    return 255;
  };
  return { p5: pick(low), p95: pick(high) };
}

function qualityCheck(canvas) {
  const small = grayscale(canvas);
  const blur = laplacianVariance(small);
  let sum = 0;
  let glare = 0;
  for (let i = 0; i < small.gray.length; i += 1) {
    sum += small.gray[i];
    if (small.gray[i] >= 250) glare += 1;
  }
  const brightness = sum / small.gray.length;
  const glareRatio = glare / small.gray.length;
  const { p5, p95 } = percentiles(small.gray);
  const contrast = p95 - p5;

  const warnings = [];
  if (blur < QUALITY.blurMin) warnings.push({ code: "blurry", message: "الصورة مش واضحة، صوّر تاني في نور أحسن" });
  if (brightness < QUALITY.brightnessMin) warnings.push({ code: "too_dark", message: "الإضاءة ضعيفة" });
  if (brightness > QUALITY.brightnessMax) warnings.push({ code: "too_bright", message: "الإضاءة قوية أوي" });
  if (glareRatio > QUALITY.glareMax) warnings.push({ code: "glare", message: "فيه انعكاس على الورق" });
  if (contrast < QUALITY.contrastMin) warnings.push({ code: "low_contrast", message: "تباين ضعيف" });

  return {
    passed: warnings.length === 0,
    warnings,
    metrics: {
      blur_variance: Math.round(blur),
      brightness: Math.round(brightness),
      glare_ratio: Number(glareRatio.toFixed(4)),
      contrast: Math.round(contrast),
    },
  };
}

/* ---------- الرفع والقراءة ---------- */

function setError(message) {
  const node = $("upload-error");
  node.textContent = message;
  node.hidden = !message;
}

async function onFile(file) {
  setError("");
  if (!file) return;
  if (!/^image\/(jpeg|png|webp)$/.test(file.type)) {
    setError("الملف مش صورة مدعومة. JPEG أو PNG أو WebP بس.");
    return;
  }
  if (file.size > MAX_MB * 1024 * 1024) {
    setError(`الملف أكبر من ${MAX_MB} ميجا. صغّره أو صوّره بجودة أقل.`);
    return;
  }

  const { blob, canvas } = await prepare(file);
  state.file = file;
  state.prepared = { blob, canvas };

  $("preview").src = URL.createObjectURL(blob);
  show("preview-wrap", true);
  show("step-result", false);
  show("step-correct", false);
  show("step-error", false);

  const quality = qualityCheck(canvas);
  state.quality = quality;
  if (!quality.passed) {
    $("quality-reasons").textContent = quality.warnings.map((warning) => warning.message).join(" · ");
    show("step-quality", true);
  } else {
    show("step-quality", false);
  }
}

function providerRows(count) {
  const list = $("progress");
  list.innerHTML = "";
  for (let i = 1; i <= count; i += 1) {
    const item = document.createElement("li");
    item.innerHTML = `<span>قراءة ${i}</span><span class="dot">بنسأل…</span>`;
    list.appendChild(item);
  }
}

async function runRead(allowLowQuality = false) {
  if (!state.prepared) return;
  show("step-quality", false);
  show("step-error", false);
  show("step-result", false);
  show("step-loading", true);
  providerRows(3);
  $("read-btn").disabled = true;

  const form = new FormData();
  form.append("image", state.prepared.blob, "prescription.jpg");
  form.append("allow_low_quality", allowLowQuality ? "true" : "false");
  form.append("consent", "none");

  try {
    const response = await fetch("/api/v1/read", { method: "POST", body: form });
    const body = await response.json();
    if (!response.ok) {
      show("step-loading", false);
      showError(body.detail || { message: "حصل خطأ غير متوقع" });
      return;
    }
    state.result = body;
    render(body);
    show("step-loading", false);
    show("step-result", true);
  } catch (error) {
    show("step-loading", false);
    showError({ message: "مش قادرين نوصل للسيرفر. اتأكد إنه شغال وجرّب تاني.", detail: String(error) });
  } finally {
    $("read-btn").disabled = false;
  }
}

function showError(detail) {
  $("error-message").textContent = detail.message || "حصل خطأ";
  const box = $("error-detail");
  if (detail.providers || detail.details) {
    box.querySelector("pre").textContent = JSON.stringify(detail.providers || detail.details, null, 2);
    box.hidden = false;
  } else {
    box.hidden = true;
  }
  show("step-error", true);
}

/* ---------- العرض ---------- */

function badge(validation, confidence) {
  const map = {
    in_db: ["ok", "موجود في القاعدة"],
    review: ["review", "محتاج مراجعة"],
    not_in_db: ["missing", "مش موجود في القاعدة"],
    reading_error: ["low", "خطأ قراءة"],
    db_unavailable: ["missing", "القاعدة مش متاحة"],
  };
  const [cls, text] = map[validation.status] || ["missing", validation.status];
  const confidenceText = confidence === "high" ? "متأكد" : "راجع";
  return `<span class="badge ${cls}">${text}</span> <span class="badge ${confidence === "high" ? "ok" : "review"}">${confidenceText}</span>`;
}

function cell(value) {
  return value ? escapeHtml(value) : '<span class="empty">—</span>';
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[character]));
}

function render(result) {
  const failed = result.providers.filter((provider) => !provider.ok);
  $("provider-note").textContent = failed.length
    ? `قراءة واحدة مش ردّت، النتيجة من ${result.stats.providers_ok} قراءات`
    : `النتيجة من ${result.stats.providers_ok} قراءات متفقة`;

  const wrap = $("table-wrap");
  if (!result.medicines.length) {
    wrap.innerHTML = '<p class="hint">مفيش دوا اتفق عليه. كل السطور اللي اتقرت موجودة تحت في «مش مقروء».</p>';
  } else {
    const head = `<tr><th>${FIELD_LABELS.name}</th>${FIELDS.slice(1).map((field) => `<th>${FIELD_LABELS[field]}</th>`).join("")}<th>التحقق</th><th></th></tr>`;
    const rows = result.medicines.map((row, index) => {
      const candidates = (row.validation.candidates || [])
        .slice(0, 3)
        .map((candidate) => `<li>${escapeHtml(candidate.name)} ${escapeHtml(candidate.strength || "")} · ${Math.round(candidate.score * 100)}%</li>`)
        .join("");
      return `<tr>
        <td>${cell(row.name)}${candidates ? `<ul class="candidates">${candidates}</ul>` : ""}</td>
        ${FIELDS.slice(1).map((field) => `<td>${cell(row[field])}</td>`).join("")}
        <td>${badge(row.validation, row.confidence)}</td>
        <td><button class="small" data-correct="${index}">صحّح</button></td>
      </tr>`;
    }).join("");
    wrap.innerHTML = `<table>${head}${rows}</table>`;
    wrap.querySelectorAll("[data-correct]").forEach((button) => {
      button.addEventListener("click", () => openCorrection(Number(button.dataset.correct)));
    });
  }

  const unclearList = $("unclear-list");
  unclearList.innerHTML = "";
  if (!result.unclear.length) {
    unclearList.innerHTML = '<li><span class="reason">مفيش حاجة مش مقروءة في القراءة دي.</span></li>';
  }
  result.unclear.forEach((item) => {
    const readings = Object.entries(item.readings || {})
      .map(([provider, value]) => `${escapeHtml(provider)}: ${escapeHtml(value || "—")}`)
      .join(" · ");
    const li = document.createElement("li");
    li.innerHTML = `<div class="text">${escapeHtml(item.text)}</div>
      <div class="reason">${escapeHtml(item.reason)}</div>
      ${readings ? `<div class="readings">${readings}</div>` : ""}`;
    unclearList.appendChild(li);
  });

  const rawBox = $("raw-replies");
  rawBox.innerHTML = "";
  const rawEntries = Object.entries(result.raw_replies || {});
  show("raw-empty", rawEntries.length === 0);
  rawEntries.forEach(([provider, text]) => {
    const details = document.createElement("details");
    details.innerHTML = `<summary>رد ${escapeHtml(provider)} الخام</summary><pre>${escapeHtml(text)}</pre>`;
    rawBox.appendChild(details);
  });
}

/* ---------- التصحيح ---------- */

function openCorrection(index) {
  const row = state.result.medicines[index];
  const container = $("correct-rows");
  container.innerHTML = "";
  const line = document.createElement("div");
  line.className = "correct-line";
  line.dataset.index = String(index);
  line.innerHTML = `<div class="grid">${FIELDS.map((field) => `
    <label class="field"><span>${FIELD_LABELS[field]}</span>
      <input data-field="${field}" value="${escapeHtml(row[field] || "")}" />
    </label>`).join("")}</div>`;
  container.appendChild(line);
  show("step-correct", true);
  $("correction-status").textContent = "";
  $("step-correct").scrollIntoView({ behavior: "smooth" });
}

async function saveCorrection() {
  if (!state.result) return;
  const medicines = state.result.medicines.map((row) => ({ ...row }));
  document.querySelectorAll(".correct-line").forEach((line) => {
    const index = Number(line.dataset.index);
    line.querySelectorAll("input[data-field]").forEach((input) => {
      medicines[index][input.dataset.field] = input.value.trim();
    });
  });

  const payload = {
    image_id: state.result.image_id,
    corrected_result: {
      medicines: medicines.map((row) => Object.fromEntries(FIELDS.map((field) => [field, row[field] || ""]))),
      unclear: state.result.unclear.map((item) => item.text),
      notes: state.result.notes.join(" / "),
    },
    consent: $("consent").value,
  };

  const status = $("correction-status");
  status.textContent = "بنحفظ…";
  try {
    const response = await fetch("/api/v1/corrections", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) {
      status.textContent = body.detail?.message || "التصحيح ما اتحفظش";
      return;
    }
    status.textContent = `اتحفظ ${body.id} · عدد الفروق: ${body.diff.length}`;
    show("step-correct", false);
  } catch (error) {
    status.textContent = "مش قادرين نوصل للسيرفر";
  }
}

/* ---------- ربط الأحداث ---------- */

$("drop").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", (event) => onFile(event.target.files[0]));
$("drop").addEventListener("dragover", (event) => event.preventDefault());
$("drop").addEventListener("drop", (event) => {
  event.preventDefault();
  const files = Array.from(event.dataTransfer.files || []);
  if (files.length > 1) {
    setError("صورة واحدة بس في المرة.");
    return;
  }
  onFile(files[0]);
});
$("read-btn").addEventListener("click", () => runRead(false));
$("quality-continue").addEventListener("click", () => runRead(true));
$("quality-retry").addEventListener("click", () => $("file").click());
$("retry-btn").addEventListener("click", () => runRead(true));
$("reset-btn").addEventListener("click", () => {
  state.file = null;
  state.prepared = null;
  show("preview-wrap", false);
  show("step-result", false);
  show("step-quality", false);
  show("step-correct", false);
  $("file").value = "";
});
$("save-correction").addEventListener("click", saveCorrection);
$("cancel-correction").addEventListener("click", () => show("step-correct", false));
