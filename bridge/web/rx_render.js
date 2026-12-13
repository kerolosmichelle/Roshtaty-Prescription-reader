/* RxRender - يرسم رد البوت في الصفحة.
   الاستخدام: RxRender.render(document.getElementById("box"), payload)
   payload = نفس اللي راجع من parse_reply في بايثون. */
(function (global) {
  "use strict";

  var COLUMNS = [
    ["name", "الدواء"],
    ["strength", "التركيز"],
    ["form", "الشكل"],
    ["dose", "الجرعة"],
    ["frequency", "التكرار"],
    ["duration", "المدة"]
  ];

  function elem(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function asText(value) {
    if (value === null || value === undefined) { return ""; }
    if (typeof value === "string") { return value; }
    if (typeof value === "object") {
      try { return JSON.stringify(value); } catch (err) { return ""; }
    }
    return String(value);
  }

  function rawView(container, raw, note) {
    var box = elem("div", "rx-raw");
    box.appendChild(elem("p", "rx-raw-note", note || "الرد زي ما وصل، من غير ترتيب."));
    box.appendChild(elem("pre", "rx-raw-text", asText(raw) || "مفيش نص في الرد."));
    container.appendChild(box);
  }

  function render(container, payload) {
    if (!container) { return; }
    container.textContent = "";
    var raw = (payload && typeof payload === "object") ? asText(payload.raw) : asText(payload);
    try {
      if (!payload || typeof payload !== "object") {
        rawView(container, raw, "مفيش رد منظم.");
        return;
      }
      if (payload.ok !== true) {
        var why = payload.error ? ("الرد مش بالشكل المطلوب: " + asText(payload.error)) : "الرد مش بالشكل المطلوب.";
        rawView(container, raw, why);
        return;
      }

      var meds = Array.isArray(payload.medicines) ? payload.medicines : [];
      var unclear = Array.isArray(payload.unclear) ? payload.unclear : [];
      var notes = asText(payload.notes);
      var wrap = elem("div", "rx-card");

      if (meds.length) {
        var table = elem("table", "rx-table");
        var thead = elem("thead");
        var headRow = elem("tr");
        for (var c = 0; c < COLUMNS.length; c += 1) {
          headRow.appendChild(elem("th", null, COLUMNS[c][1]));
        }
        thead.appendChild(headRow);
        table.appendChild(thead);
        var tbody = elem("tbody");
        for (var i = 0; i < meds.length; i += 1) {
          var row = elem("tr");
          for (var j = 0; j < COLUMNS.length; j += 1) {
            var value = (meds[i] && typeof meds[i] === "object") ? asText(meds[i][COLUMNS[j][0]]) : "";
            var cell = elem("td", value ? null : "rx-empty", value || "-");
            /* "50 mg" read in an RTL cell comes out "mg 50"; a value with no
               Arabic in it keeps its own direction and stays right-aligned. */
            if (value && !/[\u0600-\u06FF]/.test(value)) { cell.dir = "ltr"; }
            row.appendChild(cell);
          }
          tbody.appendChild(row);
        }
        table.appendChild(tbody);
        wrap.appendChild(table);
      } else {
        wrap.appendChild(elem("p", "rx-none", "مفيش أدوية ظاهرة في الرد."));
      }

      if (unclear.length) {
        var unclearBox = elem("div", "rx-unclear");
        unclearBox.appendChild(elem("p", "rx-unclear-title", "حاجات مش واضحة:"));
        var list = elem("ul", "rx-unclear-list");
        for (var u = 0; u < unclear.length; u += 1) {
          list.appendChild(elem("li", null, asText(unclear[u])));
        }
        unclearBox.appendChild(list);
        wrap.appendChild(unclearBox);
      }

      if (notes.trim()) {
        var notesBox = elem("div", "rx-notes");
        notesBox.appendChild(elem("p", "rx-notes-title", "ملاحظات:"));
        notesBox.appendChild(elem("p", "rx-notes-text", notes));
        wrap.appendChild(notesBox);
      }

      if (raw.trim()) {
        var details = elem("details", "rx-raw-details");
        details.appendChild(elem("summary", null, "الرد الأصلي"));
        details.appendChild(elem("pre", "rx-raw-text", raw));
        wrap.appendChild(details);
      }

      container.appendChild(wrap);
    } catch (err) {
      container.textContent = "";
      rawView(container, raw, "حصلت مشكلة في العرض، دي الرسالة زي ما وصلت.");
    }
  }

  global.RxRender = { render: render };
}(window));
