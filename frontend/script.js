/* ==========================================================================
   Roshtaty — frontend logic
   ========================================================================== */

const API_BASE = window.location.protocol === "file:" ? "http://127.0.0.1:5000" : "";

const SAMPLES = ["assets/sample-prescription.png", "assets/sample-prescription-2.png"];
const HISTORY_KEY = "Roshtaty.history.v1";
const HISTORY_LIMIT = 6;
const MAX_UPLOAD_MB = 10;
const ALLOWED_TYPES = /^image\/(png|jpe?g|webp|bmp|tiff)$/i;

/* --------------------------------------------------------------------------
   Language: Egyptian-facing Arabic first, English second
   -------------------------------------------------------------------------- */

const LANG_KEY = "Roshtaty.lang.v1";

const I18N = {
    en: {
        metaDescription: "Roshtaty turns a photo of any prescription into a clean, structured list of medicines, doses, frequency and duration.",
        pageTitle: "Roshtaty — Prescription Reader",
        brandName: "Roshtaty",
        brandTagline: "Prescription reader",
        homeLabel: "Roshtaty home",
        mainNavLabel: "Main",
        langLabel: "Language",
        navHow: "How it works",
        navHistory: "History",
        newScan: "New scan",
        welcomeTitle: "Welcome to Roshtaty",
        welcomeLede: "We're in the early stages of development.",
        welcomeBody: "Our prescription recognition system is still being improved, and its reading accuracy is currently limited. We're working to make it more accurate, reliable and useful.",
        welcomeWarning: "Results may contain errors. Do not use them to make medication or treatment decisions without verification by a qualified pharmacist or healthcare professional.",
        welcomeThanks: "Thank you for your patience, and for being part of the journey.",
        welcomeSign: "The Roshtaty Team",
        welcomeButton: "I understand, continue",
        eyebrow: "Early build",
        heroTitle: "A prescription,<br><em>read back clearly.</em>",
        heroCopy: "Photograph a printed or handwritten prescription. Roshtaty reads the page with OCR and lays out every medicine, strength, dose, frequency and course length in one list you can check against the paper.",
        pointPrivateKey: "Private",
        pointPrivateValue: "Images are deleted straight after reading.",
        pointStructuredKey: "Structured",
        pointStructuredValue: "Name, strength, dose, frequency, duration.",
        pointCheckableKey: "Checkable",
        pointCheckableValue: "The raw OCR text stays next to the summary.",
        safetyLabel: "Safety notice",
        safetyCopy: "<strong>A reading aid, not a prescription.</strong> Roshtaty misreads handwriting and photos often. Check every line against the paper prescription, and have a pharmacist confirm it, before any medicine is taken.",
        scannerLabel: "Prescription scanner",
        stepOne: "Step 01",
        stepTwo: "Step 02",
        uploadTitle: "Upload a prescription",
        resultsTitle: "What the page says",
        dropzoneLabel: "Choose a prescription image or drop it here",
        dropTitle: "Drop a photo here",
        dropSub: 'or <span class="link-look">browse your files</span>',
        dropHint: "Up to 10 MB · sharp, well-lit photos work best",
        previewAlt: "Selected prescription preview",
        removeTitle: "Remove image",
        ocrEngine: "OCR engine",
        enginePaddleEn: "PaddleOCR (English)",
        enginePaddleAr: "PaddleOCR (Arabic)",
        engineTelegram: "Telegram bot",
        extractButton: "Read this prescription",
        orWord: "or",
        sampleButton: "Try a sample prescription",
        cameraButton: "Take a photo",
        pasteHint: "or paste a screenshot with Ctrl + V",
        toastPasted: "Image pasted from the clipboard.",
        privacyNote: "Images are processed once and deleted immediately. Nothing is stored on the server.",
        emptyTitle: "Nothing read yet",
        emptyCopy: "The medicine list, the dosing lines and the raw OCR text all appear here.",
        loadingTitle: "Reading the page",
        loadingCopy: "Straightening the image, then pulling out every line of text.",
        copyButton: "Copy",
        rawTextTitle: "Raw OCR text",
        historyKicker: "On this device",
        historyTitle: "Recent scans",
        clearHistory: "Clear history",
        howKicker: "How it works",
        howTitle: "From photo to medicine list",
        step1Title: "Upload or drop",
        step1Copy: "Take a photo with your phone or drag in a scan. JPG, PNG, WEBP, BMP and TIFF are supported.",
        step2Title: "OCR reads the page",
        step2Copy: "The image is straightened, cleaned and upscaled, then Tesseract extracts every line of text.",
        step3Title: "Details are organized",
        step3Copy: "Medicine names, strengths, doses, frequency and course length are pulled into a structured summary.",
        footerNote: "Built with Flask, OpenCV and Tesseract OCR. For informational use — always follow your doctor's advice.",
        statusIdle: "Waiting for image",
        statusReady: "Ready to scan",
        statusReading: "Reading…",
        statusDone: "Completed",
        statusError: "Not recognized",
        statusSaved: "Saved scan",
        statusLoadingSample: "Loading sample…",
        statusSampleFailed: "Sample failed",
        errNoFile: "Choose an image first.",
        errType: "Unsupported file type. Use JPG, PNG, WEBP, BMP or TIFF.",
        errSize: "That image is {size}. The limit is {limit} MB.",
        errTitle: "We could not read this image",
        retry: "Try again",
        chipPatient: "Patient",
        chipDate: "Date",
        chipDoctor: "Doctor",
        chipSource: "Source",
        chipEngine: "OCR engine",
        statScore: "OCR score",
        statOneMedicine: "Medicine found",
        statManyMedicines: "Medicines found",
        statTime: "Processing time",
        dose: "Dose",
        frequency: "Frequency",
        duration: "Duration",
        unnamedMedicine: "Unnamed medicine",
        noMedicineDetails: "Text was read, but no medicine details were recognised. Open the raw text below to review the scan.",
        wordsRead: "{count} words read",
        rxTitle: "Prescription check",
        rxConflicts: "{count} conflicts",
        rxOneConflict: "1 conflict",
        rxToCheck: "{count} to check",
        rxNone: "no conflict found in the database",
        rxInsteadOf: "Instead of {name}",
        rxSource: "label source",
        rxReviewTitle: "Check these picks against the paper",
        rxNotChecked: "Not checked: {names} — {reason}",
        rxUnplacedTitle: "Lines the database does not hold",
        rxUnplacedTag: "Not in the database",
        rxUnplacedHint: "Check this line against the paper prescription before anything is taken.",
        rxNotInDatabase: "{count} not in the database",
        rxLine: "line {n}",
        bandHigh: "confident",
        bandMedium: "check this",
        bandLow: "weak match",
        toastSavedScan: "This is a saved scan. Choose a new image to scan again.",
        toastNoImage: "Choose a prescription image first.",
        toastRead: "Prescription read — {count} {word} found.",
        medicineOne: "medicine",
        medicineMany: "medicines",
        toastFailed: "Extraction failed. Please try again.",
        toastCopied: "Summary copied to clipboard.",
        toastCopyFailed: "Copy failed — use the download buttons.",
        toastTxt: ".txt report downloaded.",
        toastCsv: ".csv spreadsheet downloaded.",
        toastCleared: "Scan history cleared.",
        justNow: "Just now",
        minutesAgo: "{count} min ago",
        hoursAgo: "{count} h ago",
        savedScan: "Saved scan",
        tagMedicine: "{count} medicine",
        tagMedicines: "{count} medicines",
        apiNoText: "No readable text was found. Try a sharper, well-lit photo.",
        apiInvalidImage: "That file could not be opened as an image.",
        apiTooLarge: "That image is too large for the server.",
        apiUnsupportedType: "That file type is not supported. Use JPG, PNG, WEBP, BMP or TIFF.",
        apiEngineUnavailable: "That OCR engine is not available on this server.",
        apiOcrFailed: "The OCR step failed. Try again, or try a different engine.",
        confidenceTitle: "This page was hard to read",
        confidenceBody: "It is a short slip, and the reader was not sure of every line. Check each line against the paper before anything is taken.",
        confidenceTag: "Check on paper",
        confidenceTagLabel: "Needs checking against the paper prescription",
        noteNoEngine: "This server has no OCR engine installed, so photo scanning cannot run here.",
        noteEngineMissing: "{name} is not installed on this server. Choose Tesseract, or install the PaddleOCR packages to use it.",
        noteNoArabic: "This engine has no Arabic reading on the server yet, so Arabic handwriting will not be recognised. You can still read a printed prescription.",
        tagNotInstalled: "not installed here",
        reportTitle: "Roshtaty — Prescription summary",
        reportPatient: "Patient",
        reportAge: "Age",
        reportDate: "Date",
        reportDoctor: "Doctor",
        reportNotes: "Notes",
        reportRaw: "Raw OCR text",
        csvHeaders: ["Medicine", "Strength", "Form", "Dose", "Frequency", "Duration", "Instructions"],
    },
    ar: {
        metaDescription: "روشتاتي بيحوّل صورة أي روشتة لقايمة أدوية منظّمة، بالجرعات وعدد المرات ومدة العلاج.",
        pageTitle: "روشتاتي — قارئ الروشتات",
        brandName: "روشتاتي",
        brandTagline: "قارئ الروشتات",
        homeLabel: "روشتاتي — الصفحة الرئيسية",
        mainNavLabel: "القائمة",
        langLabel: "اللغة",
        navHow: "إزاي بيشتغل",
        navHistory: "السجل",
        newScan: "روشتة جديدة",
        welcomeTitle: "أهلًا بيك في روشتاتي",
        welcomeLede: "إحنا لسه في أول الطريق.",
        welcomeBody: "نظام قراءة الروشتات لسه بيتطوّر، ودقته محدودة دلوقتي. بنشتغل على إنه يبقى أدق وأوثق وأنفع.",
        welcomeWarning: "النتايج ممكن يكون فيها غلط. متستخدمهاش في قرار دواء أو علاج من غير ما صيدلي أو دكتور مؤهّل يراجعها.",
        welcomeThanks: "شكرًا على صبرك، وعلى إنك جزء من التجربة.",
        welcomeSign: "فريق روشتاتي",
        welcomeButton: "فهمت، يلا نكمّل",
        eyebrow: "نسخة تجريبية",
        heroTitle: "روشتة الدكتور،<br><em>تتقرا وتتظبط.</em>",
        heroCopy: "صوّر الروشتة المطبوعة أو المكتوبة بخط الإيد. روشتاتي بيقرا الصفحة ويطلّع كل دواء وتركيزه وجرعته وعدد مراته ومدة العلاج في قايمة واحدة تراجعها على الورق.",
        pointPrivateKey: "خصوصية",
        pointPrivateValue: "الصور بتتمسح بعد القراءة على طول.",
        pointStructuredKey: "منظّمة",
        pointStructuredValue: "الاسم والتركيز والجرعة وعدد المرات والمدة.",
        pointCheckableKey: "قابلة للمراجعة",
        pointCheckableValue: "النص اللي اتقرأ موجود جنب الملخص.",
        safetyLabel: "تنبيه مهم",
        safetyCopy: "<strong>ده مساعد للقراءة، مش روشتة.</strong> روشتاتي بيغلط في الخط وفي الصور كتير. راجع كل سطر على الروشتة الأصلية، وخلّي الصيدلي يتأكد منه، قبل أي دواء يتاخد.",
        scannerLabel: "قارئ الروشتات",
        stepOne: "خطوة 01",
        stepTwo: "خطوة 02",
        uploadTitle: "ارفع الروشتة",
        resultsTitle: "اللي مكتوب في الروشتة",
        dropzoneLabel: "اختار صورة الروشتة أو اسحبها هنا",
        dropTitle: "اسحب الصورة هنا",
        dropSub: 'أو <span class="link-look">اختار من الملفات</span>',
        dropHint: "لحد 10 ميجا · الصورة الواضحة وإضاءتها الكويسة بتفرق",
        previewAlt: "الصورة اللي اخترتها",
        removeTitle: "شيل الصورة",
        ocrEngine: "محرّك القراءة",
        enginePaddleEn: "PaddleOCR (إنجليزي)",
        enginePaddleAr: "PaddleOCR (عربي)",
        engineTelegram: "بوت تليجرام",
        extractButton: "اقرا الروشتة",
        orWord: "أو",
        sampleButton: "جرّب روشتة نموذج",
        cameraButton: "صوّر بالكاميرا",
        pasteHint: "أو الصق صورة بـ Ctrl + V",
        toastPasted: "الصورة اتلصقت من الكليبورد.",
        privacyNote: "الصور بتتعالج مرة واحدة وتتمسح فورًا. مفيش حاجة بتتخزن على السيرفر.",
        emptyTitle: "لسه مفيش حاجة اتقرأت",
        emptyCopy: "قايمة الأدوية وسطور الجرعات والنص اللي اتقرأ هيظهروا هنا.",
        loadingTitle: "بيقرا الصفحة",
        loadingCopy: "بيعدّل الصورة، وبعدين بيطلّع كل سطر فيها.",
        copyButton: "انسخ",
        rawTextTitle: "النص اللي اتقرأ",
        historyKicker: "على الجهاز ده",
        historyTitle: "آخر الروشتات",
        clearHistory: "امسح السجل",
        howKicker: "إزاي بيشتغل",
        howTitle: "من صورة لقايمة أدوية",
        step1Title: "ارفع أو اسحب",
        step1Copy: "صوّر بالموبايل أو اسحب سكان. JPG و PNG و WEBP و BMP و TIFF كلهم مدعومين.",
        step2Title: "المحرّك بيقرا الصفحة",
        step2Copy: "الصورة بتتعدّل وتتنضّف وتتكبّر، وبعدين Tesseract بيطلّع كل سطر.",
        step3Title: "التفاصيل بتترتب",
        step3Copy: "أسماء الأدوية والتركيزات والجرعات وعدد المرات ومدة العلاج بتتجمع في ملخص منظّم.",
        footerNote: "مبني بـ Flask و OpenCV و Tesseract OCR. للمعرفة بس — اتبع كلام دكتورك دايمًا.",
        statusIdle: "مستني صورة",
        statusReady: "جاهز للقراءة",
        statusReading: "بيقرا…",
        statusDone: "خلصت",
        statusError: "متعرفتش",
        statusSaved: "روشتة محفوظة",
        statusLoadingSample: "بيحمّل النموذج…",
        statusSampleFailed: "النموذج مافتحش",
        errNoFile: "اختار صورة الأول.",
        errType: "نوع الملف مش مدعوم. استخدم JPG أو PNG أو WEBP أو BMP أو TIFF.",
        errSize: "الصورة حجمها {size}. الحد الأقصى {limit} ميجا.",
        errTitle: "مقدرناش نقرا الصورة دي",
        retry: "جرّب تاني",
        chipPatient: "المريض",
        chipDate: "التاريخ",
        chipDoctor: "الدكتور",
        chipSource: "المصدر",
        chipEngine: "المحرّك",
        statScore: "دقة القراءة",
        statOneMedicine: "دواء اتلقى",
        statManyMedicines: "أدوية اتلقت",
        statTime: "وقت المعالجة",
        dose: "الجرعة",
        frequency: "عدد المرات",
        duration: "المدة",
        unnamedMedicine: "دواء من غير اسم",
        noMedicineDetails: "النص اتقرأ، بس مفيش تفاصيل أدوية اتعرّفت. افتح النص اللي تحت وراجعه.",
        wordsRead: "{count} كلمة اتقرأت",
        rxTitle: "مراجعة الروشتة",
        rxConflicts: "{count} تعارض",
        rxOneConflict: "تعارض واحد",
        rxToCheck: "{count} محتاجين مراجعة",
        rxNone: "مفيش تعارض في قاعدة البيانات",
        rxInsteadOf: "بدل {name}",
        rxSource: "مصدر التحذير",
        rxReviewTitle: "راجع الاختيارات دي على الورق",
        rxNotChecked: "مش اتفحص: {names} — {reason}",
        rxUnplacedTitle: "سطور مش موجودة في قاعدة البيانات",
        rxUnplacedTag: "مش في قاعدة البيانات",
        rxUnplacedHint: "راجع السطر ده على الروشتة الأصلية قبل أي دواء يتاخد.",
        rxNotInDatabase: "{count} مش في قاعدة البيانات",
        rxLine: "سطر {n}",
        bandHigh: "متأكد",
        bandMedium: "راجعه",
        bandLow: "ترشيح ضعيف",
        toastSavedScan: "دي روشتة محفوظة. اختار صورة جديدة لو عايز تقراها تاني.",
        toastNoImage: "اختار صورة الروشتة الأول.",
        toastRead: "الروشتة اتقرأت — {count} {word}.",
        medicineOne: "دواء",
        medicineMany: "أدوية",
        toastFailed: "القراءة فشلت. جرّب تاني.",
        toastCopied: "الملخص اتنسخ.",
        toastCopyFailed: "النسخ مافيشش — استخدم أزرار التحميل.",
        toastTxt: "ملف .txt اتحمّل.",
        toastCsv: "ملف .csv اتحمّل.",
        toastCleared: "السجل اتمسح.",
        justNow: "دلوقتي",
        minutesAgo: "من {count} دقيقة",
        hoursAgo: "من {count} ساعة",
        savedScan: "روشتة محفوظة",
        tagMedicine: "{count} دواء",
        tagMedicines: "{count} أدوية",
        apiNoText: "مفيش نص مقروء في الصورة دي. جرّب صورة أوضح وإضاءتها أحسن.",
        apiInvalidImage: "الملف ده مش صورة نقدر نفتحها.",
        apiTooLarge: "الصورة كبيرة على السيرفر.",
        apiUnsupportedType: "نوع الملف ده مش مدعوم. استخدم JPG أو PNG أو WEBP أو BMP أو TIFF.",
        apiEngineUnavailable: "محرّك القراءة ده مش متاح على السيرفر.",
        apiOcrFailed: "القراءة نفسها فشلت. جرّب تاني أو جرّب محرّك تاني.",
        confidenceTitle: "الصفحة دي صعبة القراءة",
        confidenceBody: "دي روشتة قصيرة، والقراءة مش واثقة في كل سطر. راجع كل سطر على الورقة الأصلية قبل أي دواء يتاخد.",
        confidenceTag: "راجعها على الورق",
        confidenceTagLabel: "محتاج مراجعة على الروشتة الأصلية",
        noteNoEngine: "السيرفر ده مش عليه محرّك قراءة، فقراءة الصور مش هتشتغل هنا.",
        noteEngineMissing: "{name} مش متثبّت على السيرفر ده. اختار Tesseract، أو ثبّت حزم PaddleOCR لو عايز تستخدمه.",
        noteNoArabic: "المحرّك ده لسه مابيقراش عربي على السيرفر، فالخط العربي مش هيتعرّف. تقدر تقرا روشتة مطبوعة.",
        tagNotInstalled: "مش متثبّت هنا",
        reportTitle: "روشتاتي — ملخص الروشتة",
        reportPatient: "المريض",
        reportAge: "السن",
        reportDate: "التاريخ",
        reportDoctor: "الدكتور",
        reportNotes: "ملاحظات",
        reportRaw: "النص اللي اتقرأ",
        csvHeaders: ["الدواء", "التركيز", "الشكل", "الجرعة", "عدد المرات", "المدة", "ملاحظات"],
    },
};

let currentLang = "en";

function t(key, vars) {
    const table = I18N[currentLang] || I18N.en;
    let value = table[key];
    if (value === undefined) value = I18N.en[key];
    if (value === undefined) return key;
    if (Array.isArray(value)) return value;
    if (!vars) return value;
    return String(value).replace(/\{(\w+)\}/g, (match, name) =>
        Object.prototype.hasOwnProperty.call(vars, name) ? String(vars[name]) : match
    );
}

function storedLang() {
    try {
        const saved = localStorage.getItem(LANG_KEY);
        if (saved === "ar" || saved === "en") return saved;
    } catch (error) { /* storage blocked: fall through to the default */ }
    return "ar";
}

function applyLanguage(lang) {
    currentLang = lang === "en" ? "en" : "ar";
    const html = document.documentElement;
    html.lang = currentLang;
    html.dir = currentLang === "ar" ? "rtl" : "ltr";
    document.title = t("pageTitle");

    document.querySelectorAll("[data-i18n]").forEach((node) => {
        node.textContent = t(node.dataset.i18n);
    });

    document.querySelectorAll("[data-i18n-html]").forEach((node) => {
        node.innerHTML = t(node.dataset.i18nHtml);
    });

    document.querySelectorAll("[data-i18n-attr]").forEach((node) => {
        node.dataset.i18nAttr.split(";").forEach((pair) => {
            const [attribute, key] = pair.split(":");
            if (attribute && key) node.setAttribute(attribute.trim(), t(key.trim()));
        });
    });

    document.querySelectorAll(".lang-button").forEach((button) => {
        button.setAttribute("aria-pressed", button.dataset.lang === currentLang ? "true" : "false");
    });

    // Anything the script drew itself has to be drawn again in the new language.
    if (state.statusKey) elements.statusText.textContent = t(state.statusKey);
    renderHistory();
    if (state.result && !elements.resultsContent.hidden) {
        const keepError = elements.resultsContent.dataset.state === "error";
        if (!keepError) renderResult(state.result);
    }
    if (Array.isArray(ocrModelsAvailable) && currentLang === "ar" && ocrModelsAvailable.includes("paddle-ar")) {
        selectOcrModel("paddle-ar");
    }
    updateOcrNote();
    updateEngineTagText();
}

function setLanguage(lang) {
    applyLanguage(lang);
    try { localStorage.setItem(LANG_KEY, currentLang); } catch (error) { /* ignore */ }
}


const elements = {
    dropzone: document.getElementById("dropzone"),
    imageInput: document.getElementById("imageInput"),
    preview: document.getElementById("preview"),
    previewImage: document.getElementById("previewImage"),
    fileName: document.getElementById("fileName"),
    fileSize: document.getElementById("fileSize"),
    removeFile: document.getElementById("removeFile"),
    ocrEngine: document.getElementById("ocrEngine"),
    ocrEngineButton: document.getElementById("ocrEngineButton"),
    ocrEngineValue: document.getElementById("ocrEngineValue"),
    ocrEngineMenu: document.getElementById("ocrEngineMenu"),
    ocrEngineNote: document.getElementById("ocrEngineNote"),
    extractButton: document.getElementById("extractButton"),
    sampleButton: document.getElementById("sampleButton"),
    cameraButton: document.getElementById("cameraButton"),
    cameraInput: document.getElementById("cameraInput"),
    resultsPanel: document.getElementById("resultsPanel"),
    resultsEmpty: document.getElementById("resultsEmpty"),
    resultsLoading: document.getElementById("resultsLoading"),
    resultsContent: document.getElementById("resultsContent"),
    resultMeta: document.getElementById("resultMeta"),
    statRow: document.getElementById("statRow"),
    confidenceNote: document.getElementById("confidenceNote"),
    rxAnalysis: document.getElementById("rxAnalysis"),
    medicineList: document.getElementById("medicineList"),
    botResult: document.getElementById("botResult"),
    rawText: document.getElementById("rawText"),
    rawMeta: document.getElementById("rawMeta"),
    statusPill: document.getElementById("statusPill"),
    statusText: document.getElementById("statusText"),
    copyButton: document.getElementById("copyButton"),
    downloadTxt: document.getElementById("downloadTxt"),
    downloadCsv: document.getElementById("downloadCsv"),
    newScanButton: document.getElementById("newScanButton"),
    headerNewScan: document.getElementById("headerNewScan"),
    history: document.getElementById("history"),
    historyGrid: document.getElementById("historyGrid"),
    clearHistory: document.getElementById("clearHistory"),
    toast: document.getElementById("toast"),
};

const state = {
    file: null,
    statusKey: "statusIdle",
    previewUrl: null,
    result: null,
    busy: false,
    fromHistory: false,
    toastTimer: null,
    requestId: 0,
};

/* --------------------------------------------------------------------------
   Helpers
   -------------------------------------------------------------------------- */

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function formatBytes(bytes) {
    if (!bytes) return "0 KB";
    if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function setStatus(stateName, key) {
    state.statusKey = key;
    elements.statusPill.dataset.state = stateName;
    elements.statusText.textContent = t(key);
}

function showToast(message, isError = false) {
    const toast = elements.toast;
    toast.textContent = message;
    toast.classList.toggle("is-error", isError);
    toast.classList.add("is-visible");

    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => toast.classList.remove("is-visible"), 2600);
}

function downloadFile(name, content, type) {
    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function safeFileName(result, extension) {
    const patient = result?.patient?.name || "";
    const base = (patient || "prescription")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-+|-+$/g, "")
        .slice(0, 40);

    const date = new Date().toISOString().slice(0, 10);
    return `Roshtaty-${base || "prescription"}-${date}.${extension}`;
}

/* --------------------------------------------------------------------------
   File selection
   -------------------------------------------------------------------------- */

function validateFile(file) {
    if (!file) return t("errNoFile");
    if (!ALLOWED_TYPES.test(file.type || "")) {
        return t("errType");
    }
    if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
        return t("errSize", { size: formatBytes(file.size), limit: MAX_UPLOAD_MB });
    }
    return "";
}

function setFile(file) {
    const error = validateFile(file);

    if (error) {
        showToast(error, true);
        return false;
    }

    if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);

    state.file = file;
    state.previewUrl = URL.createObjectURL(file);
    state.fromHistory = false;

    elements.previewImage.src = state.previewUrl;
    elements.fileName.textContent = file.name;
    elements.fileSize.textContent = formatBytes(file.size);
    elements.preview.hidden = false;
    elements.dropzone.hidden = true;
    elements.extractButton.disabled = false;

    state.result = null;
    showEmpty();
    setStatus("idle", "statusReady");
    return true;
}

function clearFile({ keepResult = false } = {}) {
    if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);

    state.file = null;
    state.previewUrl = null;
    state.fromHistory = false;
    state.requestId += 1;

    elements.imageInput.value = "";
    elements.preview.hidden = true;
    elements.previewImage.removeAttribute("src");
    elements.dropzone.hidden = false;
    elements.extractButton.disabled = true;
    elements.resultsPanel.setAttribute("aria-busy", "false");

    if (!keepResult) {
        state.result = null;
        showEmpty();
        setStatus("idle", "statusIdle");
    }
}

/* --------------------------------------------------------------------------
   Results rendering
   -------------------------------------------------------------------------- */

function showEmpty() {
    renderConfidenceNote(false);
    elements.resultsEmpty.hidden = false;
    elements.resultsLoading.hidden = true;
    elements.resultsContent.hidden = true;
}

function showLoading() {
    renderConfidenceNote(false);
    elements.resultsEmpty.hidden = true;
    elements.resultsLoading.hidden = false;
    elements.resultsContent.hidden = true;
}

function showResults() {
    elements.resultsEmpty.hidden = true;
    elements.resultsLoading.hidden = true;
    elements.resultsContent.hidden = false;
}

function showError(message) {
    renderConfidenceNote(false);
    elements.resultsEmpty.hidden = true;
    elements.resultsLoading.hidden = true;
    elements.resultsContent.hidden = false;
    elements.resultsContent.dataset.state = "error";

    elements.resultMeta.innerHTML = "";
    elements.statRow.innerHTML = "";
    elements.rawText.textContent = "";
    elements.rawMeta.textContent = "";
    if (elements.rxAnalysis) {
        elements.rxAnalysis.hidden = true;
        elements.rxAnalysis.innerHTML = "";
    }
    resultActionsState(false);

    elements.medicineList.innerHTML = `
        <div class="medicine-empty is-error">
            <strong class="error-title">${escapeHtml(t("errTitle"))}</strong>
            <span>${escapeHtml(message)}</span>
            <div class="error-action">
                <button class="button button-small button-secondary" id="retryButton" type="button">${escapeHtml(t("retry"))}</button>
            </div>
        </div>
    `;

    const retry = document.getElementById("retryButton");
    if (retry) retry.addEventListener("click", runExtraction);
}

const API_ERROR_KEYS = {
    no_text: "apiNoText",
    invalid_image: "apiInvalidImage",
    file_too_large: "apiTooLarge",
    unsupported_type: "apiUnsupportedType",
    ocr_engine_unavailable: "apiEngineUnavailable",
    ocr_failed: "apiOcrFailed",
    missing_file: "apiNoText",
    empty_filename: "apiNoText",
};

function describeError(error) {
    const key = error && error.apiCode ? API_ERROR_KEYS[error.apiCode] : null;
    if (key) return t(key);
    return (error && error.message) || t("toastFailed");
}

function resultActionsState(enabled) {
    [elements.copyButton, elements.downloadTxt, elements.downloadCsv].forEach((button) => {
        button.disabled = !enabled;
    });
}

function metaChip(icon, label, value) {
    return `
        <span class="meta-chip">
            ${icon}
            <span>${escapeHtml(label)}</span>
            <strong>${escapeHtml(value)}</strong>
        </span>
    `;
}

const ICON_PATIENT = `<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="6.5" r="3.2" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M3.8 17c.5-3.2 3-5.2 6.2-5.2s5.7 2 6.2 5.2" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>`;
const ICON_CALENDAR = `<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="3" y="4.5" width="14" height="12.5" rx="2" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M3 8.5h14M7 2.8v3.4M13 2.8v3.4" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>`;
const ICON_DOCTOR = `<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2.5v4M8 6.5h4M6 9h8v3.5a4 4 0 0 1-8 0V9Z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const ICON_FILE = `<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5.5 2.8h6L15 6.3v10.9h-9.5z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><path d="M11.5 2.8v3.5H15" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>`;

function renderConfidenceNote(low) {
    const box = elements.confidenceNote;
    if (!box) return;

    if (!low) {
        box.hidden = true;
        box.innerHTML = "";
        return;
    }

    box.innerHTML = `
        <span class="confidence-mark" aria-hidden="true">!</span>
        <div class="confidence-copy">
            <strong>${escapeHtml(t("confidenceTitle"))}</strong>
            <p>${escapeHtml(t("confidenceBody"))}</p>
        </div>
    `;
    box.hidden = false;
}

/* One bot answer: the table when it is in the RX shape, the raw reply when
   it is not. RxRender never throws, and this fallback covers the case where
   the script did not load at all. */
function renderBotResult(result) {
    const rx = result.rx || {};

    elements.resultMeta.innerHTML = [
        result.filename ? metaChip(ICON_FILE, t("chipSource"), result.filename) : "",
        metaChip(ICON_FILE, t("chipEngine"), ocrModelLabel("telegram")),
    ].join("");
    elements.statRow.innerHTML = "";
    elements.resultsContent.dataset.confidence = "high";

    if (elements.confidenceNote) {
        elements.confidenceNote.hidden = true;
        elements.confidenceNote.innerHTML = "";
    }
    if (elements.rxAnalysis) {
        elements.rxAnalysis.hidden = true;
        elements.rxAnalysis.innerHTML = "";
    }
    elements.medicineList.innerHTML = "";

    const box = elements.botResult;
    if (box) {
        box.hidden = false;
        box.innerHTML = "";
        if (window.RxRender) {
            window.RxRender.render(box, rx);
        } else {
            const pre = document.createElement("pre");
            pre.className = "rx-raw-text";
            pre.textContent = rx.raw || result.raw_text || "";
            box.appendChild(pre);
        }
    }

    elements.rawText.textContent = result.raw_text || "";
    elements.rawText.dir = "auto";
    elements.rawMeta.textContent = result.word_count ? t("wordsRead", { count: result.word_count }) : "";

    resultActionsState(true);
    showResults();
}

function renderResult(result) {
    state.result = result;
    elements.resultsContent.dataset.state = "ok";

    /* The Telegram bot answers in its own shape: the six-column table from
       rx_render.js, or the bot's own words when the answer is not that shape. */
    if (result.rx) {
        renderBotResult(result);
        return;
    }
    if (elements.botResult) {
        elements.botResult.hidden = true;
        elements.botResult.innerHTML = "";
    }

    const patient = result.patient || {};
    const medicines = Array.isArray(result.medicines) ? result.medicines : [];

    /* Page confidence: a short slip is read, but nothing on it is certain. */
    const pageConfidence = result.page_confidence
        || (result.low_confidence ? "low" : "high");
    const lowConfidence = pageConfidence === "low" || result.low_confidence === true;
    elements.resultsContent.dataset.confidence = pageConfidence;
    renderConfidenceNote(lowConfidence);

    /* Meta chips */
    const chips = [];
    if (patient.name) chips.push(metaChip(ICON_PATIENT, t("chipPatient"), patient.name));
    if (patient.date) chips.push(metaChip(ICON_CALENDAR, t("chipDate"), patient.date));
    if (patient.doctor) chips.push(metaChip(ICON_DOCTOR, t("chipDoctor"), patient.doctor));
    if (result.filename) chips.push(metaChip(ICON_FILE, t("chipSource"), result.filename));
    const engine = ocrModelOptions().find(option => option.dataset.value === result.ocr_engine);
    if (engine) chips.push(metaChip(ICON_FILE, t("chipEngine"), ocrModelLabel(result.ocr_engine)));
    elements.resultMeta.innerHTML = chips.join("");

    /* Stats */
    const seconds = Math.max(0.1, (result.processing_ms || 0) / 1000).toFixed(1);
    elements.statRow.innerHTML = `
        <div class="stat">
            <span class="stat-value">${Math.round(result.confidence || 0)}%</span>
            <span class="stat-label">${escapeHtml(t("statScore"))}</span>
        </div>
        <div class="stat">
            <span class="stat-value">${medicines.length}</span>
            <span class="stat-label">${escapeHtml(medicines.length === 1 ? t("statOneMedicine") : t("statManyMedicines"))}</span>
        </div>
        <div class="stat">
            <span class="stat-value">${seconds}s</span>
            <span class="stat-label">${escapeHtml(t("statTime"))}</span>
        </div>
    `;

    /* Medicines */
    if (!medicines.length) {
        elements.medicineList.innerHTML = `
            <div class="medicine-empty">${escapeHtml(t("noMedicineDetails"))}</div>
        `;
    } else {
        elements.medicineList.innerHTML = medicines.map((medicine, index) => {
            const details = [
                [t("dose"), medicine.dose],
                [t("frequency"), medicine.frequency],
                [t("duration"), medicine.duration],
            ]
                .map(
                    ([label, value]) => `
                        <div>
                            <span>${label}</span>
                            <strong class="${value ? "" : "is-muted"}">${escapeHtml(value || "\u2014")}</strong>
                        </div>
                    `
                )
                .join("");

            const badge = medicine.form
                ? `<span class="med-form-badge">${escapeHtml(medicine.form)}</span>`
                : medicine.duration
                    ? `<span class="med-duration">${escapeHtml(medicine.duration)}</span>`
                    : "";

            const confirm = lowConfidence
                ? `<span class="med-confirm" title="${escapeHtml(t("confidenceTagLabel"))}">${escapeHtml(t("confidenceTag"))}</span>`
                : "";

            const note = medicine.instructions
                ? `<p class="med-note">
                        <svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.5" fill="none" stroke="currentColor" stroke-width="1.2"/><path d="M8 7.2v3.4M8 4.9v.1" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
                        ${escapeHtml(medicine.instructions)}
                   </p>`
                : "";

            return `
                <article class="medicine">
                    <div class="med-top">
                        <span class="med-index">${index + 1}</span>
                        <div class="med-name">
                            <h3>
                                ${escapeHtml(medicine.name || t("unnamedMedicine"))}
                                ${medicine.strength ? `<span class="med-strength">${escapeHtml(medicine.strength)}</span>` : ""}
                            </h3>
                        </div>
                        ${badge}
                        ${confirm}
                    </div>
                    ${details ? `<div class="med-grid">${details}</div>` : ""}
                    ${note}
                </article>
            `;
        }).join("");
    }

    /* Medicine matching and interaction check */
    loadRxAnalysis(result);

    /* Raw text */
    if (lowConfidence && result.raw_text) {
        elements.rawText.innerHTML = String(result.raw_text)
            .split("\n")
            .map((line) => `<span class="raw-line is-unconfirmed" title="${escapeHtml(t("confidenceTagLabel"))}">${escapeHtml(line) || "&nbsp;"}</span>`)
            .join("");
    } else {
        elements.rawText.textContent = result.raw_text || "";
    }
    elements.rawText.dir = result.language === "ara" ? "rtl" : "auto";
    elements.rawMeta.textContent = result.word_count ? t("wordsRead", { count: result.word_count }) : "";

    resultActionsState(true);
    showResults();
}

/* --------------------------------------------------------------------------
   Prescription check: closest medicine per line, conflicts, options
   -------------------------------------------------------------------------- */

function rxBandLabel(band) {
    if (band === "high") return t("bandHigh");
    if (band === "medium") return t("bandMedium");
    return t("bandLow");
}

function rxShorten(value, limit = 260) {
    const clean = String(value || "")
        .replace(/\s+/g, " ")
        .replace(/^[\s()\[\]{}.,;:\u2022\u00b7-]+/, "")
        .trim();
    return clean.length > limit ? `${clean.slice(0, limit).trim()}\u2026` : clean;
}

function rxMedicineLine(medicine) {
    const parts = [medicine.brand_name || "unknown product"];
    if (medicine.strength) parts.push(medicine.strength);
    if (medicine.dosage_form) parts.push(medicine.dosage_form.toLowerCase());
    const where = Number.isInteger(medicine.line_index)
        ? `<span class="rx-line-ref">${escapeHtml(t("rxLine", { n: medicine.line_index + 1 }))}</span>`
        : "";
    return `${parts.join(" \u00b7 ")} ${where}`.trim();
}

async function loadRxAnalysis(result) {
    const box = elements.rxAnalysis;
    if (!box) return;

    /* A bot answer is already structured; there is no OCR text to check. */
    if (result && result.rx) return;

    box.hidden = true;
    box.innerHTML = "";

    const text = result && typeof result.raw_text === "string" ? result.raw_text : "";
    if (!text.trim()) return;

    try {
        const response = await fetch(`${API_BASE}/api/v1/analysis/prescription`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                text,
                patient_name: (result.patient && result.patient.name) || null,
            }),
        });
        if (!response.ok) return;

        const data = await response.json();
        if (data && data.success) renderRxAnalysis(data);
    } catch (error) {
        console.warn("Prescription check unavailable", error);
    }
}

/* The analysis API's reasons are sentences, not codes. The ones it emits today
   are translated here; anything else keeps the server's own words rather than
   inventing a meaning. */
const RX_REASON_AR = {
    "the line has no name-like text": "السطر ملهوش نص يشبه اسم دواء",
    "no medicine name in the database is close to this line":
        "مفيش اسم دواء في قاعدة البيانات قريب من السطر ده",
};

function describeRxReason(reason) {
    const text = String(reason || "").trim();
    if (!text) return "";
    if (currentLang !== "ar") return text;
    return text
        .split(";")
        .map((part) => RX_REASON_AR[part.trim()] || part.trim())
        .filter(Boolean)
        .join("؛ ");
}

function renderRxAnalysis(data) {    const box = elements.rxAnalysis;
    if (!box) return;

    const findings = Array.isArray(data.interactions) ? data.interactions : [];
    const proposals = Array.isArray(data.substitutions) ? data.substitutions : [];
    const medicines = Array.isArray(data.medicines) ? data.medicines : [];
    const unchecked = Array.isArray(data.unchecked) ? data.unchecked : [];
    /* A line the database cannot place is still a line of the prescription, so
       it is listed, in its own calm state, instead of disappearing. */
    const notInDb = medicines.filter((medicine) => medicine.status === "not_in_database");
    const placed = medicines.filter((medicine) => medicine.status !== "not_in_database");
    const review = placed.filter((medicine) => medicine.needs_review);
    const strong = findings.filter((finding) => finding.severity === "high").length;

    if (!findings.length && !review.length && !unchecked.length && !medicines.length) return;

    const counts = [];
    if (findings.length) {
        counts.push(findings.length === 1 ? t("rxOneConflict") : t("rxConflicts", { count: findings.length }));
    }
    if (review.length) counts.push(t("rxToCheck", { count: review.length }));
    if (notInDb.length) counts.push(t("rxNotInDatabase", { count: notInDb.length }));
    if (!counts.length) counts.push(t("rxNone"));

    const header = `
        <div class="rx-head">
            <span class="rx-mark ${strong ? "is-alert" : findings.length ? "is-warn" : "is-ok"}" aria-hidden="true">${strong || findings.length ? "!" : "\u2713"}</span>
            <div>
                <strong>${escapeHtml(t("rxTitle"))}</strong>
                <span>${escapeHtml(counts.join(" \u00b7 "))}</span>
            </div>
        </div>
    `;

    const findingCards = findings.map((finding) => {
        const proposal = proposals.find((entry) => entry.conflict_rule === finding.rule
            && entry.reconsider && finding.medicines.some((medicine) =>
                medicine.product_id === entry.reconsider.product_id));

        const medsInline = (finding.medicines || [])
            .map((medicine) => rxMedicineLine(medicine))
            .join(" + ");

        const evidence = finding.evidence || {};
        const quote = evidence.label_quote
            ? `<blockquote class="rx-quote">${escapeHtml(rxShorten(evidence.label_quote))}</blockquote>`
            : "";
        const source = typeof evidence.source_url === "string" && /^https:\/\//.test(evidence.source_url)
            ? `<a class="rx-source" href="${escapeHtml(evidence.source_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(t("rxSource"))}</a>`
            : "";

        let options = "";
        if (proposal) {
            const items = (proposal.options || []).map((option) => `
                <li>
                    <strong>${escapeHtml(option.brand_name)}</strong>
                    ${option.strength ? `<span class="rx-option-strength">${escapeHtml(option.strength)}</span>` : ""}
                    ${option.dosage_form ? `<span class="rx-option-form">${escapeHtml(String(option.dosage_form).toLowerCase())}</span>` : ""}
                    <em>${escapeHtml((option.generic_names || []).join(", "))}</em>
                </li>
            `).join("");
            const note = proposal.note
                ? `<p class="rx-note">${escapeHtml(proposal.note)}</p>`
                : "";
            options = `
                <div class="rx-options">
                    <p class="rx-options-title">
                        ${escapeHtml(t("rxInsteadOf", { name: proposal.reconsider.brand_name || "—" }))}
                    </p>
                    ${items ? `<ul>${items}</ul>` : ""}
                    ${note}
                    ${items ? `<p class="rx-note rx-advisory">${escapeHtml(proposal.advisory)}</p>` : ""}
                </div>
            `;
        }

        return `
            <article class="rx-finding is-${escapeHtml(finding.severity || "medium")}">
                <h4>${escapeHtml(finding.title)}</h4>
                <p>${escapeHtml(finding.message)}</p>
                ${medsInline ? `<p class="rx-meds">${medsInline}</p>` : ""}
                ${quote}
                ${source}
                ${options}
            </article>
        `;
    }).join("");

    const reviewBlock = review.length
        ? `
            <div class="rx-review">
                <p class="rx-review-title">${escapeHtml(t("rxReviewTitle"))}</p>
                <ul>
                    ${review.map((medicine) => `
                        <li>
                            <code>${escapeHtml(rxShorten(medicine.raw_line, 60))}</code>
                            <span class="rx-arrow" aria-hidden="true">\u2192</span>
                            <strong>${escapeHtml(medicine.brand_name || "no product")}</strong>
                            <span class="rx-band" data-band="${escapeHtml(medicine.band || "")}">${escapeHtml(rxBandLabel(medicine.band))}</span>
                            ${medicine.review_reason ? `<em>${escapeHtml(medicine.review_reason)}</em>` : ""}
                        </li>
                    `).join("")}
                </ul>
            </div>
        `
        : "";

    const unplacedBlock = notInDb.length
        ? `
            <div class="rx-unplaced">
                <p class="rx-unplaced-title">${escapeHtml(t("rxUnplacedTitle"))}</p>
                <ul>
                    ${notInDb.map((medicine) => `
                        <li>
                            <code>${escapeHtml(rxShorten(medicine.raw_line, 60))}</code>
                            <span class="rx-unplaced-tag">${escapeHtml(t("rxUnplacedTag"))}</span>
                            ${medicine.reason ? `<em>${escapeHtml(describeRxReason(medicine.reason))}</em>` : ""}
                            <span class="rx-unplaced-hint">${escapeHtml(t("rxUnplacedHint"))}</span>
                        </li>
                    `).join("")}
                </ul>
            </div>
        `
        : "";

    const uncheckedBlock = unchecked.length
        ? `<p class="rx-unchecked">${escapeHtml(t("rxNotChecked", {
            names: unchecked.map((item) => item.brand_name || "—").join("، "),
            reason: unchecked[0].reason,
        }))}</p>`
        : "";

    box.innerHTML = `
        ${header}
        <div class="rx-body">
            ${findingCards}
            ${reviewBlock}
            ${unplacedBlock}
            ${uncheckedBlock}
            <p class="rx-disclaimer">${escapeHtml(data.disclaimer || "")}</p>
        </div>
    `;
    box.hidden = false;
}

/* --------------------------------------------------------------------------
   API
   -------------------------------------------------------------------------- */

async function runExtraction() {
    if (state.busy) return;

    if (!state.file) {
        if (state.fromHistory) {
            showToast(t("toastSavedScan"), true);
            return;
        }
        showToast(t("toastNoImage"), true);
        return;
    }

    state.busy = true;
    const requestId = ++state.requestId;

    elements.extractButton.disabled = true;
    elements.resultsPanel.setAttribute("aria-busy", "true");
    setStatus("working", "statusReading");
    showLoading();

    try {
        const formData = new FormData();
        formData.append("image", state.file);
        formData.append("ocr_engine", elements.ocrEngine.value);

        const response = await fetch(`${API_BASE}/extract-text`, {
            method: "POST",
            body: formData,
        });

        let data = null;
        try {
            data = await response.json();
        } catch {
            data = null;
        }

        // A newer scan (or a reset) superseded this request.
        if (requestId !== state.requestId) return;

        if (!response.ok || !data || !data.success) {
            const failure = new Error(
                data && data.error
                    ? data.error
                    : `The server returned an error (${response.status}).`
            );
            if (data && typeof data.code === "string") failure.apiCode = data.code;
            throw failure;
        }

        renderResult(data);
        setStatus("done", "statusDone");
        saveToHistory(data);
        showToast(t("toastRead", {
            count: data.medicines.length,
            word: data.medicines.length === 1 ? t("medicineOne") : t("medicineMany"),
        }));
    } catch (error) {
        if (requestId !== state.requestId) return;

        console.error(error);
        setStatus("error", "statusError");
        showError(describeError(error));
        showToast(t("toastFailed"), true);
    } finally {
        state.busy = false;

        if (requestId === state.requestId) {
            elements.extractButton.disabled = !state.file;
            elements.resultsPanel.setAttribute("aria-busy", "false");
        }
    }
}

/* --------------------------------------------------------------------------
   History
   -------------------------------------------------------------------------- */

function readHistory() {
    try {
        const raw = localStorage.getItem(HISTORY_KEY);
        const parsed = raw ? JSON.parse(raw) : [];
        return Array.isArray(parsed) ? parsed : [];
    } catch {
        return [];
    }
}

function writeHistory(entries) {
    try {
        localStorage.setItem(HISTORY_KEY, JSON.stringify(entries));
    } catch {
        /* Storage may be full or disabled — history is a nice-to-have. */
    }
}

function makeThumbnail(file) {
    return new Promise((resolve) => {
        const image = new Image();
        const url = URL.createObjectURL(file);

        image.onload = () => {
            const width = 320;
            const height = Math.round((image.height / image.width) * width);
            const canvas = document.createElement("canvas");
            canvas.width = width;
            canvas.height = height;

            canvas.getContext("2d").drawImage(image, 0, 0, width, height);
            URL.revokeObjectURL(url);

            try {
                resolve(canvas.toDataURL("image/jpeg", 0.72));
            } catch {
                resolve("");
            }
        };

        image.onerror = () => {
            URL.revokeObjectURL(url);
            resolve("");
        };

        image.src = url;
    });
}

async function saveToHistory(result) {
    const thumbnail = state.file ? await makeThumbnail(state.file) : "";

    const entry = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        createdAt: Date.now(),
        filename: result.filename || state.file?.name || "prescription",
        thumbnail,
        patient: result.patient || {},
        raw_text: result.raw_text || "",
        confidence: result.confidence || 0,
        word_count: result.word_count || 0,
        processing_ms: result.processing_ms || 0,
        medicines: result.medicines || [],
        ocr_engine: result.ocr_engine || "",
        rx: result.rx || null,
    };

    const entries = [entry, ...readHistory()].slice(0, HISTORY_LIMIT);
    writeHistory(entries);
    renderHistory(entries);
}

function relativeTime(timestamp) {
    const diff = Date.now() - timestamp;
    const minutes = Math.round(diff / 60000);

    if (minutes < 1) return t("justNow");
    if (minutes < 60) return t("minutesAgo", { count: minutes });

    const hours = Math.round(minutes / 60);
    if (hours < 24) return t("hoursAgo", { count: hours });

    return new Date(timestamp).toLocaleDateString(currentLang === "ar" ? "ar-EG" : undefined, {
        day: "2-digit",
        month: "short",
    });
}

function renderHistory(entries = readHistory()) {
    if (!entries.length) {
        elements.history.hidden = true;
        elements.historyGrid.innerHTML = "";
        return;
    }

    elements.history.hidden = false;
    elements.historyGrid.innerHTML = entries
        .map((entry) => {
            const title = entry.patient?.name || entry.filename || "Prescription";
            const meta = entry.patient?.date
                ? `${entry.patient.date} · ${relativeTime(entry.createdAt)}`
                : relativeTime(entry.createdAt);
            const count = entry.medicines?.length || 0;

            return `
                <div class="history-card" role="button" tabindex="0" data-entry-id="${escapeHtml(entry.id)}" aria-label="Open saved scan for ${escapeHtml(title)}">
                    <span class="history-thumb">
                        ${entry.thumbnail ? `<img src="${entry.thumbnail}" alt="">` : ""}
                    </span>
                    <span class="history-body">
                        <span class="history-title">${escapeHtml(title)}</span>
                        <span class="history-sub">${escapeHtml(meta)}</span>
                        <span class="history-tags">
                            <span class="history-tag">${escapeHtml(count === 1 ? t("tagMedicine", { count }) : t("tagMedicines", { count }))}</span>
                            <span class="history-tag">${Math.round(entry.confidence)}%</span>
                        </span>
                    </span>
                </div>
            `;
        })
        .join("");

    elements.historyGrid.querySelectorAll("[data-entry-id]").forEach((card) => {
        const open = () => restoreHistory(card.dataset.entryId);

        card.addEventListener("click", open);
        card.addEventListener("keydown", (event) => {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                open();
            }
        });
    });
}

function restoreHistory(id) {
    if (state.busy) return;

    const entry = readHistory().find((item) => item.id === id);
    if (!entry) return;

    state.file = null;
    state.fromHistory = true;

    if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
    state.previewUrl = null;

    if (entry.thumbnail) {
        elements.previewImage.src = entry.thumbnail;
        elements.fileName.textContent = entry.filename;
        elements.fileSize.textContent = t("savedScan");
        elements.preview.hidden = false;
        elements.dropzone.hidden = true;
    } else {
        elements.preview.hidden = true;
        elements.dropzone.hidden = false;
    }

    elements.extractButton.disabled = true;

    renderResult(entry);
    setStatus("done", "statusSaved");

    document.querySelector(".workspace").scrollIntoView({ behavior: "smooth", block: "start" });
}

/* --------------------------------------------------------------------------
   Sample prescriptions
   -------------------------------------------------------------------------- */

async function loadSample(index = 0) {
    if (state.busy) return;

    elements.sampleButton.disabled = true;
    setStatus("working", "statusLoadingSample");

    try {
        const response = await fetch(SAMPLES[index % SAMPLES.length]);
        if (!response.ok) throw new Error("Sample image could not be loaded.");

        const blob = await response.blob();
        const name = SAMPLES[index % SAMPLES.length].split("/").pop();

        const file = new File([blob], name, { type: "image/png" });

        if (!setFile(file)) return;

        await runExtraction();
    } catch (error) {
        console.error(error);
        setStatus("error", "statusSampleFailed");
        showError(error.message || "Could not load the sample image.");
    } finally {
        elements.sampleButton.disabled = false;
    }
}

/* --------------------------------------------------------------------------
   Copy / download
   -------------------------------------------------------------------------- */

function buildTextReport(result) {
    const patient = result.patient || {};
    const lines = [t("reportTitle"), "=".repeat(32)];

    if (patient.name) lines.push(`${t("reportPatient")}: ${patient.name}`);
    if (patient.age) lines.push(`${t("reportAge")}: ${patient.age}`);
    if (patient.date) lines.push(`${t("reportDate")}: ${patient.date}`);
    if (patient.doctor) lines.push(`${t("reportDoctor")}: ${patient.doctor}`);
    if (patient.name || patient.age || patient.date || patient.doctor) lines.push("");

    (result.medicines || []).forEach((medicine, index) => {
        lines.push(`${index + 1}. ${medicine.name}${medicine.strength ? ` ${medicine.strength}` : ""}${medicine.form ? ` (${medicine.form})` : ""}`);
        if (medicine.dose) lines.push(`   ${t("dose")}: ${medicine.dose}`);
        if (medicine.frequency) lines.push(`   ${t("frequency")}: ${medicine.frequency}`);
        if (medicine.duration) lines.push(`   ${t("duration")}: ${medicine.duration}`);
        if (medicine.instructions) lines.push(`   ${t("reportNotes")}: ${medicine.instructions}`);
        lines.push("");
    });

    if (result.raw_text) {
        lines.push("-".repeat(32), t("reportRaw"), "-".repeat(32), result.raw_text);
    }

    return lines.join("\n");
}

function buildCsv(result) {
    const escapeCell = (value) => `"${String(value ?? "").replace(/"/g, '""')}"`;
    const rows = [t("csvHeaders")];

    (result.medicines || []).forEach((medicine) => {
        rows.push([
            medicine.name,
            medicine.strength,
            medicine.form,
            medicine.dose,
            medicine.frequency,
            medicine.duration,
            medicine.instructions,
        ]);
    });

    return rows.map((row) => row.map(escapeCell).join(",")).join("\r\n");
}

async function copyReport() {
    if (!state.result) return;

    const text = buildTextReport(state.result);

    try {
        await navigator.clipboard.writeText(text);
        showToast(t("toastCopied"));
    } catch {
        const area = document.createElement("textarea");
        area.value = text;
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();

        const copied = document.execCommand("copy");
        area.remove();

        showToast(copied ? t("toastCopied") : t("toastCopyFailed"), !copied);
    }
}

/* --------------------------------------------------------------------------
   Wiring
   -------------------------------------------------------------------------- */

elements.dropzone.addEventListener("click", () => elements.imageInput.click());

elements.dropzone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        elements.imageInput.click();
    }
});

elements.imageInput.addEventListener("change", () => {
    const file = elements.imageInput.files[0];
    if (file) setFile(file);
});

["dragenter", "dragover"].forEach((type) => {
    elements.dropzone.addEventListener(type, (event) => {
        event.preventDefault();
        elements.dropzone.classList.add("is-dragging");
    });
});

["dragleave", "drop"].forEach((type) => {
    elements.dropzone.addEventListener(type, (event) => {
        event.preventDefault();
        elements.dropzone.classList.remove("is-dragging");
    });
});

elements.dropzone.addEventListener("drop", (event) => {
    const file = event.dataTransfer.files[0];
    if (file) setFile(file);
});

elements.removeFile.addEventListener("click", () => clearFile());

elements.extractButton.addEventListener("click", runExtraction);

elements.sampleButton.addEventListener("click", () => loadSample(0));

elements.cameraButton.addEventListener("click", () => elements.cameraInput.click());

elements.cameraInput.addEventListener("change", () => {
    const file = elements.cameraInput.files[0];
    if (file) setFile(file);
    elements.cameraInput.value = "";
});

/* A screenshot on the clipboard is how a lot of people bring a prescription in. */
document.addEventListener("paste", (event) => {
    const items = event.clipboardData ? Array.from(event.clipboardData.items || []) : [];
    const imageItem = items.find((item) => item.kind === "file" && /^image\//i.test(item.type));
    if (!imageItem) return;

    const file = imageItem.getAsFile();
    if (!file) return;

    event.preventDefault();
    if (state.busy) return;

    const named = new File([file], file.name || `pasted-${Date.now()}.png`, { type: file.type });
    if (setFile(named)) showToast(t("toastPasted"));
});

elements.copyButton.addEventListener("click", copyReport);

elements.downloadTxt.addEventListener("click", () => {
    if (!state.result) return;
    downloadFile(safeFileName(state.result, "txt"), buildTextReport(state.result), "text/plain;charset=utf-8");
    showToast(t("toastTxt"));
});

elements.downloadCsv.addEventListener("click", () => {
    if (!state.result) return;
    downloadFile(safeFileName(state.result, "csv"), buildCsv(state.result), "text/csv;charset=utf-8");
    showToast(t("toastCsv"));
});

function resetToNewScan() {
    clearFile();
    document.querySelector(".workspace").scrollIntoView({ behavior: "smooth", block: "start" });
    window.setTimeout(() => elements.dropzone.focus({ preventScroll: true }), 350);
}

elements.newScanButton.addEventListener("click", resetToNewScan);
elements.headerNewScan.addEventListener("click", resetToNewScan);

elements.clearHistory.addEventListener("click", () => {
    writeHistory([]);
    renderHistory([]);
    showToast(t("toastCleared"));
});

/* --------------------------------------------------------------------------
   Startup
   -------------------------------------------------------------------------- */

renderHistory();

/* --------------------------------------------------------------------------
   OCR model menu
   -------------------------------------------------------------------------- */

function ocrModelOptions() {
    return Array.from(elements.ocrEngineMenu.querySelectorAll("[data-value]"));
}

function ocrModelLabel(value) {
    const option = ocrModelOptions().find(item => item.dataset.value === value);
    const name = option ? option.querySelector(".ocr-engine-option-name") : null;
    return name ? name.textContent.trim() : value;
}

function ocrMenuOpen() {
    return !elements.ocrEngineMenu.hidden;
}

/* Engine ids the server reported, or null while that is still unknown. */
let ocrModelsAvailable = null;

/* Languages the server says it can read, read from /api/health and never assumed.
   It reports either ocr_language ("eng") or ocr_languages (["eng", "ara"]). */
let ocrLanguages = null;

function engineReadsArabic() {
    if (!Array.isArray(ocrLanguages)) return false;
    return ocrLanguages.some((item) => {
        const lang = String(item || "").toLowerCase();
        return lang === "ar" || lang === "ara" || lang === "arabic" || lang.startsWith("ar-");
    });
}

/* Keeps the "not installed here" tags in the current language. */
function updateEngineTagText() {
    for (const option of ocrModelOptions()) {
        const tag = option.querySelector(".ocr-engine-option-tag");
        if (!tag || tag.hidden) continue;
        tag.textContent = t("tagNotInstalled");
    }
}

function updateOcrNote() {
    const note = elements.ocrEngineNote;
    const value = elements.ocrEngine.value;

    if (!Array.isArray(ocrModelsAvailable)) {
        note.hidden = true;
        note.textContent = "";
        return;
    }

    if (!ocrModelsAvailable.length) {
        note.hidden = false;
        note.textContent = t("noteNoEngine");
        return;
    }

    if (!ocrModelsAvailable.includes(value)) {
        note.hidden = false;
        note.textContent = t("noteEngineMissing", { name: ocrModelLabel(value) });
        return;
    }

    /* The bot reads Arabic and English alike, so the Arabic warning does not apply. */
    if (value === "telegram") {
        note.hidden = true;
        note.textContent = "";
        return;
    }

    if (currentLang === "ar" && !engineReadsArabic(value)) {
        note.hidden = false;
        note.textContent = t("noteNoArabic");
        return;
    }

    note.hidden = true;
    note.textContent = "";
}

function selectOcrModel(value) {
    elements.ocrEngine.value = value;
    elements.ocrEngineValue.textContent = ocrModelLabel(value);
    for (const option of ocrModelOptions()) {
        const selected = option.dataset.value === value;
        option.setAttribute("aria-selected", selected ? "true" : "false");
        option.classList.toggle("is-selected", selected);
    }
    updateOcrNote();
}

function openOcrMenu() {
    elements.ocrEngineMenu.hidden = false;
    elements.ocrEngineButton.setAttribute("aria-expanded", "true");
    elements.ocrEngineNote.hidden = true;
    const options = ocrModelOptions();
    const current = options.find(option => option.dataset.value === elements.ocrEngine.value) || options[0];
    if (current) current.focus({ preventScroll: true });
}

function closeOcrMenu() {
    elements.ocrEngineMenu.hidden = true;
    elements.ocrEngineButton.setAttribute("aria-expanded", "false");
    updateOcrNote();
}

elements.ocrEngineButton.addEventListener("click", (event) => {
    event.stopPropagation();
    if (ocrMenuOpen()) closeOcrMenu();
    else openOcrMenu();
});

elements.ocrEngineMenu.addEventListener("click", (event) => {
    const option = event.target.closest("[data-value]");
    if (!option) return;
    selectOcrModel(option.dataset.value);
    closeOcrMenu();
    elements.ocrEngineButton.focus({ preventScroll: true });
});

elements.ocrEngineMenu.addEventListener("keydown", (event) => {
    const options = ocrModelOptions();
    const index = options.indexOf(document.activeElement);

    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const step = event.key === "ArrowDown" ? 1 : -1;
        options[(index + step + options.length) % options.length].focus({ preventScroll: true });
        return;
    }

    if ((event.key === "Enter" || event.key === " ") && index >= 0) {
        event.preventDefault();
        selectOcrModel(options[index].dataset.value);
        closeOcrMenu();
        elements.ocrEngineButton.focus({ preventScroll: true });
    }
});

document.addEventListener("click", (event) => {
    if (!ocrMenuOpen()) return;
    if (event.target.closest && event.target.closest(".ocr-engine")) return;
    closeOcrMenu();
});

document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !ocrMenuOpen()) return;
    closeOcrMenu();
    elements.ocrEngineButton.focus({ preventScroll: true });
});

selectOcrModel(elements.ocrEngine.value);

applyLanguage(storedLang());

document.querySelectorAll(".lang-button").forEach((button) => {
    button.addEventListener("click", () => {
        if (button.dataset.lang === currentLang) return;
        setLanguage(button.dataset.lang);
    });
});

async function loadOcrEngines() {
    let engines = null;

    try {
        const response = await fetch(`${API_BASE}/api/health`);
        if (response.ok) {
            const data = await response.json();
            if (Array.isArray(data.ocr_engines)) engines = data.ocr_engines;
            if (Array.isArray(data.ocr_languages)) ocrLanguages = data.ocr_languages;
            else if (typeof data.ocr_language === "string") ocrLanguages = [data.ocr_language];
        }
    } catch {
        // Leave every model selectable if the server cannot report its engines.
    }

    if (engines === null) return;

    ocrModelsAvailable = engines;

    for (const option of ocrModelOptions()) {
        const available = engines.includes(option.dataset.value);
        option.classList.toggle("is-unavailable", !available);
        const tag = option.querySelector(".ocr-engine-option-tag");
        if (tag) {
            tag.hidden = available;
            tag.textContent = available ? "" : t("tagNotInstalled");
        }
    }

    /* If the engine in the box is not on this server, move to one that is. A
       machine with no Tesseract should land on the bot, not stay on a dead
       Tesseract choice and fail the first scan. */
    if (engines.length && !engines.includes(elements.ocrEngine.value)) {
        selectOcrModel(engines[0]);
    }

    if (currentLang === "ar" && engines.includes("paddle-ar")) {
        selectOcrModel("paddle-ar");
    } else if (engines.includes("paddle-en") && currentLang !== "ar" && elements.ocrEngine.value !== "paddle-en") {
        selectOcrModel("paddle-en");
    } else {
        updateOcrNote();
    }
}

const ocrEnginesReady = loadOcrEngines();
const params = new URLSearchParams(window.location.search);
const demoParam = params.get("demo");
const sampleParam = params.get("sample");

if (demoParam !== null || sampleParam !== null) {
    const index = Number.parseInt(sampleParam || "0", 10) || 0;
    ocrEnginesReady.then(() => window.setTimeout(() => loadSample(index), 250));
}


/* --------------------------------------------------------------------------
   Welcome notice (shown before the home page)
   -------------------------------------------------------------------------- */

(function initWelcome() {
    const overlay = document.getElementById("welcomeOverlay");
    const button = document.getElementById("welcomeContinue");
    if (!overlay || !button) return;

    // Shown once per browser session. To show it on every page load,
    // set SHOW_EVERY_TIME to true.
    const SHOW_EVERY_TIME = false;
    const SEEN_KEY = "Roshtaty.welcomeSeen.v1";

    const closeNow = () => {
        overlay.remove();
        document.body.style.overflow = "";
    };

    if (!SHOW_EVERY_TIME) {
        try {
            if (sessionStorage.getItem(SEEN_KEY)) {
                closeNow();
                return;
            }
        } catch (error) { /* storage unavailable: just show the notice */ }
    }

    document.body.style.overflow = "hidden";
    button.focus({ preventScroll: true });

    button.addEventListener("click", () => {
        try { sessionStorage.setItem(SEEN_KEY, "1"); } catch (error) { /* ignore */ }
        overlay.classList.add("is-hiding");
        document.body.style.overflow = "";
        window.setTimeout(closeNow, 300);
    });
})();
