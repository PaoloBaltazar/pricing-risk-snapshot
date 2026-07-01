const form = document.getElementById("snapshot-form");
const formSection = document.getElementById("form-section");
const loadingSection = document.getElementById("loading-section");
const successSection = document.getElementById("success-section");
const errorSection = document.getElementById("error-section");
const thinSection = document.getElementById("thin-section");

const riskScoreEl = document.getElementById("risk-score");
const scoreReasonEl = document.getElementById("score-reason");
const calendlyCta = document.getElementById("calendly-cta");
const thinMessageEl = document.getElementById("thin-message");
const thinCalendlyCta = document.getElementById("thin-calendly-cta");
const errorMessageEl = document.getElementById("error-message");
const retryBtn = document.getElementById("retry-btn");
const submitBtn = document.getElementById("submit-btn");

const DEFAULT_CALENDLY = "https://calendly.com/whatineedisher/30min";

const sections = [formSection, loadingSection, successSection, errorSection, thinSection];

function showState(state) {
  const map = {
    idle: formSection,
    loading: loadingSection,
    success: successSection,
    error: errorSection,
    thin: thinSection,
  };
  sections.forEach((el) => el.classList.add("hidden"));
  map[state].classList.remove("hidden");
}

function setCalendlyLinks(url) {
  const href = url || DEFAULT_CALENDLY;
  calendlyCta.href = href;
  thinCalendlyCta.href = href;
}

async function submitSnapshot(company, email) {
  showState("loading");
  submitBtn.disabled = true;

  try {
    const response = await fetch("/api/snapshot", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ company, email }),
    });

    const data = await response.json().catch(() => ({}));

    if (response.status === 422 && data.detail?.error === "invalid_email") {
      showState("error");
      errorMessageEl.textContent =
        "That email doesn't look deliverable. Please use your work email and try again.";
      return;
    }

    if (!response.ok) {
      showState("error");
      errorMessageEl.textContent =
        data.detail?.message || "Something went wrong. Please try again.";
      return;
    }

    if (data.status === "thin") {
      showState("thin");
      thinMessageEl.textContent = data.message;
      setCalendlyLinks(data.calendly_url);
      return;
    }

    showState("success");
    riskScoreEl.textContent = data.risk_score;
    scoreReasonEl.textContent = data.score_reason;
    setCalendlyLinks(data.calendly_url);
  } catch {
    showState("error");
    errorMessageEl.textContent =
      "Network error — check your connection and try again.";
  } finally {
    submitBtn.disabled = false;
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const company = document.getElementById("company").value.trim();
  const email = document.getElementById("email").value.trim();

  if (!company || !email) return;

  submitSnapshot(company, email);
});

retryBtn.addEventListener("click", () => {
  showState("idle");
});
