const task = document.querySelector("#task");
const sequence = document.querySelector("#sequence");
const run = document.querySelector("#run");
const inject = document.querySelector("#inject");
const verify = document.querySelector("#verify");
const statusEl = document.querySelector("#status");
const traceEl = document.querySelector("#trace");
const evidenceEl = document.querySelector("#evidence");
const reviewEl = document.querySelector("#review");
const druggabilityEl = document.querySelector("#druggability");
const reportEl = document.querySelector("#report");

function pretty(value) {
  return JSON.stringify(value, null, 2);
}

run.addEventListener("click", async () => {
  run.disabled = true;
  statusEl.textContent = "running";
  traceEl.textContent = "";
  evidenceEl.textContent = "";
  reviewEl.textContent = "";
  druggabilityEl.textContent = "";
  reportEl.textContent = "";

  try {
    const response = await fetch("/api/evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        task: task.value,
        inject_hallucination: inject.checked,
        enable_literature_verification: verify.checked,
        candidate_protein_sequence: sequence.value,
      }),
    });
    const data = await response.json();
    statusEl.textContent = data.status || "done";
    traceEl.textContent = pretty(data.trace || []);
    evidenceEl.textContent = pretty(data.evidence || []);
    reviewEl.textContent = pretty(data.review || {});
    druggabilityEl.textContent = pretty(data.druggability_assessment || {});
    reportEl.textContent = data.final_report || data.draft_report || "";
  } catch (error) {
    statusEl.textContent = "error";
    reviewEl.textContent = String(error);
  } finally {
    run.disabled = false;
  }
});
