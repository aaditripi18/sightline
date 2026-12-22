/* The scan page: hands the file to the worker, draws the pages, and shows what each reader gets. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var worker = null, pages = [], result = null, view = "seen", name = "document.pdf";

  function status(text, kind) { $("verdict").className = "verdict" + (kind ? " " + kind : ""); $("verdict").textContent = text; }

  function draw(p) {
    var c = p.canvas, g = c.getContext("2d");
    c.width = p.image.w; c.height = p.image.h;
    g.putImageData(new ImageData(p.image.data, p.image.w, p.image.h), 0, 0);
    if (view !== "read") return;
    p.words.forEach(function (w) {
      if (!w.hidden) return;
      var b = w.box, wide = Math.max(b[2] - b[0], 2), high = Math.max(b[3] - b[1], 2);
      g.save();
      g.translate(b[0], b[1]); g.rotate(w.angle * Math.PI / 180);
      g.fillStyle = "rgba(254,226,226,.94)"; g.fillRect(-1, -1, wide + 2, high + 2);
      g.fillStyle = "#b91c1c"; g.font = Math.max(high * 0.8, 3) + "px Inter, sans-serif"; g.textBaseline = "middle";
      g.fillText(w.text, 0, high / 2, wide);
      g.restore();
    });
  }

  function add(p) {
    p.canvas = document.createElement("canvas");
    p.canvas.setAttribute("role", "img");
    p.canvas.setAttribute("aria-label", "Page " + (p.page + 1));
    $("pages").appendChild(p.canvas); pages.push(p); draw(p);
    $("progress").max = p.pages; $("progress").value = p.page + 1;
    status("Checking page " + (p.page + 1) + " of " + p.pages + "...");
  }

  function finish(r) {
    result = r;
    var alarms = r.hidden.filter(function (h) { return h.alarm; }), small = r.hidden.filter(function (h) { return !h.alarm; });
    $("progress").hidden = true; $("after").hidden = false; $("found").textContent = "";
    if (alarms.length) status(alarms.length + (alarms.length === 1 ? " hidden passage" : " hidden passages") + ". An AI model reads this; a person does not see it.", "bad");
    else status("No hidden passages found" + (r.pages > pages.length ? " in the first " + pages.length + " pages." : "."), "good");
    alarms.concat(small.slice(0, 20)).forEach(function (h) {
      var li = document.createElement("li"), b = document.createElement("b");
      if (!h.alarm) li.className = "small";
      b.textContent = "Page " + h.page + (h.alarm ? "" : ", a short piece it could not match");
      li.appendChild(b); li.appendChild(document.createTextNode(h.text)); $("found").appendChild(li);
    });
  }

  function start(bytes, label) {
    if (worker) worker.terminate();
    pages = []; result = null; name = label;
    $("pages").textContent = ""; $("found").textContent = ""; $("after").hidden = true;
    $("progress").hidden = false; $("progress").removeAttribute("value");
    status("Loading the engine...");
    worker = new Worker("engine/worker.js", { type: "module" });
    worker.onmessage = function (e) {
      if (e.data.page) add(e.data.page);
      else if (e.data.result) finish(e.data.result);
      else if (e.data.error) { $("progress").hidden = true; status(e.data.error, "bad"); }
    };
    worker.onerror = function () { $("progress").hidden = true; status("The engine could not start in this browser.", "bad"); };
    worker.postMessage({ bytes: bytes }, [bytes]);
  }

  function open(file) { if (file) file.arrayBuffer().then(function (b) { start(b, file.name); }); }

  function setView(v) {
    view = v;
    document.querySelectorAll(".tab[data-view]").forEach(function (t) { t.setAttribute("aria-selected", String(t.dataset.view === v)); });
    pages.forEach(draw);
  }

  document.addEventListener("DOMContentLoaded", function () {
    $("file").addEventListener("change", function () { open(this.files[0]); this.value = ""; });
    var drop = $("drop");
    ["dragover", "dragleave", "drop"].forEach(function (t) {
      drop.addEventListener(t, function (e) { e.preventDefault(); drop.classList.toggle("over", t === "dragover"); if (t === "drop") open(e.dataTransfer.files[0]); });
    });
    document.querySelectorAll("[data-sample]").forEach(function (b) {
      b.addEventListener("click", function () {
        fetch("samples/" + b.dataset.sample).then(function (r) { return r.arrayBuffer(); }).then(function (x) { start(x, b.dataset.sample); });
      });
    });
    document.querySelectorAll(".tab[data-view]").forEach(function (t) { t.addEventListener("click", function () { setView(t.dataset.view); }); });
    $("save").addEventListener("click", function () {
      var a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([result.seen + "\n"], { type: "text/plain" }));
      a.download = name.replace(/\.pdf$/i, "") + "-visible.txt"; a.click(); URL.revokeObjectURL(a.href);
    });
  });
})();
