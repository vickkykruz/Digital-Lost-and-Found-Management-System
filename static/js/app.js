document.documentElement.classList.add("js");

/* ---------- Step-by-step report form ---------- */
function initWizard(form) {
  const steps = [...form.querySelectorAll(".wstep")];
  const bars = [...form.querySelectorAll(".wizard-steps span")];
  const label = form.querySelector("[data-step-label]");
  // Server-side errors: open the first step that has one.
  let index = Math.max(0, steps.findIndex((s) => s.querySelector(".has-error")));

  function show(i) {
    index = i;
    steps.forEach((s, n) => s.classList.toggle("active", n === i));
    bars.forEach((b, n) => b.classList.toggle("on", n <= i));
    if (label) label.textContent = `Step ${i + 1} of ${steps.length}: ${steps[i].dataset.title}`;
    if (steps[i].dataset.review !== undefined) fillReview();
    const h = steps[i].querySelector("h2");
    if (h) { h.setAttribute("tabindex", "-1"); h.focus({ preventScroll: true }); }
    form.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function valid(step) {
    for (const el of step.querySelectorAll("input, select, textarea")) {
      if (!el.checkValidity()) { el.reportValidity(); return false; }
    }
    return true;
  }

  function fillReview() {
    form.querySelectorAll("[data-review-for]").forEach((dd) => {
      const name = dd.dataset.reviewFor;
      const el = form.elements[name];
      let text = "";
      if (!el) return;
      if (el instanceof RadioNodeList) {
        const checked = form.querySelector(`input[name="${name}"]:checked`);
        text = checked ? checked.closest(".chip").querySelector("label").textContent.trim() : "";
      } else if (el.tagName === "SELECT") {
        text = el.value ? el.options[el.selectedIndex].text : "";
      } else if (el.type === "file") {
        text = el.files.length ? el.files[0].name : "No photo";
      } else if (el.type === "date" && el.value) {
        text = new Date(el.value + "T00:00").toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
      } else {
        text = el.value;
      }
      dd.textContent = text || "Not given";
    });
  }

  form.addEventListener("click", (e) => {
    const next = e.target.closest("[data-next]");
    const prev = e.target.closest("[data-prev]");
    if (next) { e.preventDefault(); if (valid(steps[index])) show(index + 1); }
    if (prev) { e.preventDefault(); show(index - 1); }
  });
  // Pressing Enter in a text field moves forward instead of submitting early.
  form.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.tagName === "INPUT" && index < steps.length - 1) {
      e.preventDefault();
      if (valid(steps[index])) show(index + 1);
    }
  });
  show(index);
}
document.querySelectorAll("form[data-wizard]").forEach(initWizard);

/* ---------- First-visit tour ---------- */
(function () {
  const dlg = document.getElementById("tour");
  if (!dlg || typeof dlg.showModal !== "function") return;
  const KEY = "lf-tour-done";
  const slides = [...dlg.querySelectorAll(".tour-slide")];
  const dots = [...dlg.querySelectorAll(".tour-dots span")];
  const next = dlg.querySelector("[data-tour-next]");
  let i = 0;

  function show(n) {
    i = n;
    slides.forEach((s, k) => s.classList.toggle("active", k === n));
    dots.forEach((d, k) => d.classList.toggle("on", k === n));
    next.textContent = n === slides.length - 1 ? "Get started" : "Next";
  }
  function done() {
    try { localStorage.setItem(KEY, "1"); } catch (e) { /* storage blocked: fine */ }
    dlg.close();
  }
  next.addEventListener("click", () => (i < slides.length - 1 ? show(i + 1) : done()));
  dlg.querySelector("[data-tour-skip]").addEventListener("click", done);
  dlg.addEventListener("cancel", done);
  document.querySelectorAll("[data-open-tour]").forEach((b) =>
    b.addEventListener("click", () => { show(0); dlg.showModal(); })
  );

  let seen = false;
  try { seen = localStorage.getItem(KEY) === "1"; } catch (e) { seen = true; }
  if (!seen && dlg.dataset.auto !== undefined) { show(0); dlg.showModal(); }
})();

/* ---------- Photo picker: show the chosen file name ---------- */
document.querySelectorAll(".upload input[type=file]").forEach((input) => {
  input.addEventListener("change", () => {
    const out = input.closest(".upload").querySelector("[data-file-name]");
    if (out) out.textContent = input.files.length ? input.files[0].name : "Choose a photo (optional)";
  });
});

/* ---------- Browse filters submit on change ---------- */
document.querySelectorAll("form[data-autosubmit] select").forEach((s) =>
  s.addEventListener("change", () => s.form.submit())
);
