import "./styles.css";
import {
  downloadCover,
  downloadExport,
  getMeta,
  parseJd,
  parseResume,
  pdfBlobUrl,
  pollJob,
  postJson,
  previewResume,
  startOptimize,
} from "./api";
import { clearHistory, exportHistory, importHistory, listHistory, saveHistory } from "./idb";
import {
  DEFAULT_FONT,
  FONTS,
  THEME_CATEGORIES,
  THEMES,
  FONT_PREVIEW_SENTENCE,
  applyFont,
  applyTheme,
  loadFontPreviews,
  getFont,
  getTheme,
  persistFont,
  persistTheme,
  readStoredFont,
  readStoredTheme,
  resetAppearance,
  type ThemeFilter,
} from "./theme";

type Route =
  | "/"
  | "/optimize"
  | "/analyze"
  | "/match"
  | "/cover-letter"
  | "/interview"
  | "/templates"
  | "/about"
  | "/docs"
  | "/privacy"
  | "/contributing"
  | "/security";

const routes: { path: Route; label: string }[] = [
  { path: "/optimize", label: "Optimize" },
  { path: "/analyze", label: "Analyze" },
  { path: "/match", label: "Job match" },
  { path: "/cover-letter", label: "Cover letter" },
  { path: "/interview", label: "Interview" },
  { path: "/templates", label: "Templates" },
  { path: "/about", label: "About" },
];

const savedTemplate = localStorage.getItem("templateId") || "professional_classic";
const savedSession = (() => {
  try {
    return JSON.parse(sessionStorage.getItem("ats-session-resume") || "null");
  } catch {
    return null;
  }
})();

const state = {
  meta: null as any,
  metaError: "",
  metaLoading: true,
  resume: savedSession?.resume || null,
  resumeMarkdown: savedSession?.markdown || "",
  resumeText: String(savedSession?.resume?.raw_text || savedSession?.text || "")
    .replace(/^#+\s*/gm, "")
    .replace(/\*\*/g, "")
    .trim(),
  jd: savedSession?.jd || "",
  templateId: savedTemplate,
  result: null as any,
  preview: null as any,
  previewUrl: "",
  error: "",
  busy: false,
  progress: 0,
  progressMessage: "",
  toolBusy: false,
  toolBusyLabel: "",
  toolError: "",
  toolResult: null as any,
  toolKind: "",
  resumeLocked: Boolean(savedSession?.resume || savedSession?.text),
  resumeFile: null as File | null,
  resumeFileName: savedSession?.resumeFileName || "",
  jdFileName: savedSession?.jdFileName || "",
  chatQuestion: "",
  recipientName: "",
  recipientTitle: "",
  recipientCompany: "",
  lastAiActionByPage: {} as Record<string, string>,
};

function persistResume(): void {
  sessionStorage.setItem(
    "ats-session-resume",
    JSON.stringify({
      resume: state.resume,
      markdown: state.resumeMarkdown,
      text: state.resumeText,
      resumeFileName: state.resumeFileName,
      jd: state.jd,
      jdFileName: state.jdFileName,
    }),
  );
}

function persistTemplate(id: string): void {
  if (!id) return;
  state.templateId = id;
  localStorage.setItem("templateId", id);
}

function adoptField(el: HTMLTextAreaElement | null, current: string): string {
  if (!el) return current;
  const value = el.value;
  if (!value.trim() && current.trim() && el.dataset.hydrated !== "1") return current;
  return value;
}

function markHydratedFields(): void {
  document.querySelectorAll<HTMLTextAreaElement>("#resume-text, #jd-text, #tool-resume, #tool-jd, #tool-jds").forEach((el) => {
    el.dataset.hydrated = el.value.trim() ? "1" : "0";
  });
}

function fillTextarea(id: string, value: string): void {
  const el = document.getElementById(id) as HTMLTextAreaElement | null;
  if (el && value) {
    el.value = value;
    el.dataset.hydrated = "1";
  }
}

function plainResumeText(parsed: any): string {
  const raw = String(parsed?.resume?.raw_text || "").trim();
  if (raw) return raw;
  return String(parsed?.markdown || "")
    .replace(/^#+\s*/gm, "")
    .replace(/\*\*/g, "")
    .trim();
}

function captureForm(): void {
  const resumeText = document.getElementById("resume-text") as HTMLTextAreaElement | null;
  const toolResume = document.getElementById("tool-resume") as HTMLTextAreaElement | null;
  const jdText = document.getElementById("jd-text") as HTMLTextAreaElement | null;
  const toolJd = document.getElementById("tool-jd") as HTMLTextAreaElement | null;
  const toolJds = document.getElementById("tool-jds") as HTMLTextAreaElement | null;
  const toolFile = document.getElementById("tool-resume-file") as HTMLInputElement | null;
  const resumeFile = document.getElementById("resume-file") as HTMLInputElement | null;
  const jdFile = document.getElementById("jd-file") as HTMLInputElement | null;
  const chatQuestion = document.getElementById("chat-question") as HTMLTextAreaElement | null;
  const recipientName = document.getElementById("recipient-name") as HTMLInputElement | null;
  const recipientTitle = document.getElementById("recipient-title") as HTMLInputElement | null;
  const recipientCompany = document.getElementById("recipient-company") as HTMLInputElement | null;
  const template = document.getElementById("template") as HTMLSelectElement | null;
  state.resumeText = adoptField(resumeText, state.resumeText);
  state.resumeText = adoptField(toolResume, state.resumeText);
  state.jd = adoptField(jdText, state.jd);
  state.jd = adoptField(toolJd, state.jd);
  state.jd = adoptField(toolJds, state.jd);
  if (toolFile?.files?.[0]) {
    state.resumeFile = toolFile.files[0];
    state.resumeFileName = toolFile.files[0].name;
  }
  if (resumeFile?.files?.[0]) {
    state.resumeFile = resumeFile.files[0];
    state.resumeFileName = resumeFile.files[0].name;
  }
  if (jdFile?.files?.[0]) state.jdFileName = jdFile.files[0].name;
  if (chatQuestion) state.chatQuestion = chatQuestion.value;
  if (recipientName) state.recipientName = recipientName.value;
  if (recipientTitle) state.recipientTitle = recipientTitle.value;
  if (recipientCompany) state.recipientCompany = recipientCompany.value;
  if (template?.value) persistTemplate(template.value);
}

let appearanceOpen = false;
let appearanceQuery = "";
let appearanceCategory: ThemeFilter = "all";

function currentTheme() {
  return getTheme(document.documentElement.dataset.theme || readStoredTheme());
}

function currentFont() {
  return getFont(document.documentElement.dataset.font || readStoredFont());
}

function visibleThemes() {
  const query = appearanceQuery.trim().toLowerCase();
  return THEMES.filter((theme) => {
    const matchesQuery = !query || theme.name.toLowerCase().includes(query);
    const matchesCategory = appearanceCategory === "all" || theme.categories.includes(appearanceCategory);
    return matchesQuery && matchesCategory;
  });
}

function appearancePanel(): string {
  if (!appearanceOpen) return "";
  const selected = currentTheme();
  const font = currentFont();
  const themes = visibleThemes();
  return `<div class="appearance-overlay" id="appearance-overlay">
    <div class="appearance-panel" role="dialog" aria-modal="true" aria-labelledby="appearance-title">
      <div class="appearance-header">
        <div>
          <h2 id="appearance-title">Appearance</h2>
          <p>${escapeHtml(selected.name)} · ${escapeHtml(font.name)}</p>
        </div>
        <button type="button" class="appearance-icon-btn" id="appearance-close" aria-label="Close appearance settings">×</button>
      </div>
      <div class="appearance-body">
        <input class="appearance-search" id="appearance-search" type="search" placeholder="Search themes" value="${escapeHtml(appearanceQuery)}" />
        <div class="appearance-filters" role="tablist" aria-label="Theme categories">
          ${THEME_CATEGORIES.map((category) => `<button type="button" class="appearance-filter" data-category="${category}" aria-pressed="${appearanceCategory === category}">${category[0].toUpperCase()}${category.slice(1)}</button>`).join("")}
        </div>
        <div class="appearance-theme-grid">
          ${themes.map((item) => `<button type="button" class="appearance-theme-card ${item.id === selected.id ? "is-selected" : ""}" data-theme-id="${item.id}" aria-pressed="${item.id === selected.id}">
            <span class="appearance-swatches" aria-hidden="true">${item.swatches.map((color) => `<span style="background:${color}"></span>`).join("")}</span>
            <span class="appearance-theme-name">${escapeHtml(item.name)}</span>
            ${item.id === selected.id ? `<span class="appearance-selected-label">Selected</span>` : ""}
          </button>`).join("")}
        </div>
        ${themes.length ? "" : `<p class="appearance-empty">No themes match that search.</p>`}
        <section class="appearance-font">
          <h3>Font</h3>
          <p class="appearance-font-preview" style="font-family:${font.family}">${FONT_PREVIEW_SENTENCE}</p>
          <div class="appearance-font-chips">
            ${FONTS.map((item) => `<button type="button" class="appearance-font-chip" data-font-id="${item.id}" aria-pressed="${item.id === font.id}" style="font-family:${item.family}">${escapeHtml(item.name)}</button>`).join("")}
          </div>
        </section>
      </div>
      <div class="appearance-footer">
        <button type="button" class="appearance-reset" id="appearance-reset">Reset to Default</button>
        <button type="button" class="appearance-close" id="appearance-done">Close</button>
      </div>
    </div>
  </div>`;
}

function currentRoute(): Route | "/not-found" {
  const path = location.pathname as Route;
  const known: Route[] = ["/", "/optimize", "/analyze", "/match", "/cover-letter", "/interview", "/templates", "/about", "/docs", "/privacy", "/contributing", "/security"];
  return known.includes(path) ? path : "/not-found";
}

function navigate(path: string): void {
  captureForm();
  persistResume();
  history.pushState({}, "", path);
  render();
}

function el(html: string): HTMLElement {
  const template = document.createElement("template");
  template.innerHTML = html.trim();
  return template.content.firstElementChild as HTMLElement;
}

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function layout(content: string): string {
  const route = currentRoute();
  const nav = routes
    .map((item) => `<a href="${item.path}" data-link ${route === item.path ? 'aria-current="page"' : ""}>${item.label}</a>`)
    .join("");
  return `
    <a class="skip" href="#main">Skip to content</a>
    <div class="shell">
      <header class="top">
        <a class="brand" href="/" data-link>
          <strong>ATS Resume Concierge</strong>
          <span>Your next opportunity starts with a better resume.</span>
        </a>
        <nav aria-label="Primary">
          ${nav}
          <button class="appearance-trigger" id="appearance-toggle" type="button" data-appearance-toggle aria-expanded="${appearanceOpen}" aria-haspopup="dialog">
            <span class="appearance-trigger-swatches" aria-hidden="true">${currentTheme().swatches.map((color) => `<span style="background:${color}"></span>`).join("")}</span>
            Appearance
          </button>
        </nav>
      </header>
      <main id="main">${content}</main>
      ${appearancePanel()}
      <footer class="site">
        <span>Free and open source. No registration.</span>
        <span>
          <a href="/docs" data-link>Docs</a> ·
          <a href="/privacy" data-link>Privacy</a> ·
          <a href="/contributing" data-link>Contributing</a> ·
          <a href="/security" data-link>Security</a>
        </span>
      </footer>
    </div>
  `;
}

function landing(): string {
  return `
    <section class="hero">
      <div>
        <h1>Your next opportunity starts with a better resume.</h1>
        <p class="lede">Tailor your resume to any job description, improve ATS compatibility, remove vague wording, and present your real achievements with confidence.</p>
        <div class="pills">
          <span class="pill">Free</span>
          <span class="pill">Open source</span>
          <span class="pill">No registration</span>
          <span class="pill">Privacy-conscious</span>
        </div>
        <p>
          <button class="btn" data-go="/optimize">Optimize My Resume</button>
          <button class="btn-secondary" data-go="/analyze">Explore Features</button>
        </p>
      </div>
      <aside class="hero-card">
        <h2>Three steps</h2>
        <ol>
          <li>Upload a PDF, DOCX, or TXT resume.</li>
          <li>Paste or upload the job description.</li>
          <li>Review the tailored resume, ATS explanation, and downloads.</li>
        </ol>
        <p class="muted">Documents are processed to generate your result. If Gemini is configured, text is sent to Google Gemini. Nothing is stored on the server by default.</p>
      </aside>
    </section>
    <section class="grid-3">
      <article class="card"><h3>Honest tailoring</h3><p>Wording improves. Facts stay yours. Missing metrics become questions, not invented numbers.</p></article>
      <article class="card"><h3>Explainable ATS scores</h3><p>Scores come from a deterministic engine. They are estimates, never a guarantee.</p></article>
      <article class="card"><h3>Career tools</h3><p>Analyze a resume, compare jobs, draft a cover letter, and prepare for interviews without creating an account.</p></article>
    </section>
  `;
}

function optimizePage(): string {
  const geminiNote = state.meta?.gemini_configured
    ? `Gemini is configured on the server (${state.meta.gemini_model || "default model"}). Resume text is sent to Google Gemini for tailoring.`
    : "Gemini is not configured. The app can still parse, score, and apply evidence-preserving wording improvements.";
  return `
    <section class="page">
      <h1>Optimize your resume</h1>
      <p class="muted">${geminiNote}</p>
      <div class="workspace">
        <div class="panel" style="padding:16px">
          <label for="resume-file">Upload resume</label>
          <div class="file-picker">
            <input id="resume-file" type="file" accept=".pdf,.docx,.txt,.md" />
            <span>${escapeHtml(state.resumeFileName || "No file chosen")}</span>
          </div>
          <label for="resume-text" style="margin-top:12px">Or paste resume text</label>
          <textarea id="resume-text" placeholder="Paste your resume">${escapeHtml(state.resumeText)}</textarea>
        </div>
        <div class="panel" style="padding:16px">
          <label for="jd-file">Upload job description</label>
          <div class="file-picker">
            <input id="jd-file" type="file" accept=".pdf,.docx,.txt,.md" />
            <span>${escapeHtml(state.jdFileName || "No file chosen")}</span>
          </div>
          <label for="jd-text" style="margin-top:12px">Or paste job description</label>
          <textarea id="jd-text" placeholder="Paste the job description">${escapeHtml(state.jd)}</textarea>
          <label for="template" style="margin-top:12px">Template</label>
          <select id="template">${(state.meta?.templates || [])
            .map((item: any) => `<option value="${item.id}" ${item.id === state.templateId ? "selected" : ""}>${escapeHtml(item.name)}</option>`)
            .join("")}</select>
        </div>
      </div>
      <p style="margin-top:16px">
        <button class="btn" id="tailor-btn" ${state.busy ? "disabled" : ""}>Tailor My Resume</button>
      </p>
      <div id="optimize-loading">${state.busy ? loadingState(state.progressMessage || "Optimizing your resume…") : ""}</div>
      ${state.busy ? `<div class="progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${state.progress}"><span style="width:${state.progress}%"></span></div>` : ""}
      ${state.error ? `<p class="error" role="alert">${escapeHtml(state.error)}</p>` : ""}
      ${state.result ? renderResult() : ""}
      <section class="card" style="margin-top:24px">
        <h2>Local history</h2>
        <p class="muted">Optional history stays in this browser only.</p>
        <p>
          <button class="btn-secondary" id="export-history">Export JSON</button>
          <button class="btn-secondary" id="import-history">Import JSON</button>
          <button class="btn-secondary" id="clear-history">Delete history</button>
        </p>
        <input id="history-file" class="hidden" type="file" accept="application/json" />
        <div id="history-list" class="muted">Loading history…</div>
      </section>
    </section>
  `;
}

function renderMarkdown(markdown: string): string {
  return escapeHtml(markdown || "")
    .replace(/^### (.*)$/gm, "<h4>$1</h4>")
    .replace(/^## (.*)$/gm, "<h3>$1</h3>")
    .replace(/^# (.*)$/gm, "<h2>$1</h2>")
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/^- (.*)$/gm, "<li>$1</li>")
    .replace(/(<li>.*<\/li>)/gs, "<ul>$1</ul>")
    .replace(/\n/g, "<br/>");
}

function renderResult(): string {
  const result = state.result;
  const original = result.original.score;
  const optimized = result.optimized.score;
  const bars = Object.entries(optimized.subscores)
    .map(([key, value]) => {
      const label = key.replaceAll("_", " ");
      return `<div class="bar"><span>${label}</span><div class="track"><span style="width:${value}%"></span></div><span>${value}</span></div>`;
    })
    .join("");
  const changes = (result.optimized.changes || [])
    .map(
      (change: any, index: number) => `
      <article>
        <label><input type="checkbox" data-change="${index}" ${change.accepted !== false ? "checked" : ""}/> Accept change in ${escapeHtml(change.section)}</label>
        <p><strong>Before:</strong> ${escapeHtml(change.original)}</p>
        <p><strong>After:</strong> ${escapeHtml(change.revised)}</p>
        <p class="muted">${escapeHtml(change.rationale)}</p>
      </article>`,
    )
    .join("");
  const notice = aiBanner(result);
  return `
    ${notice}
    <section class="grid-2" style="margin-top:24px">
      <article class="card">
        <p class="muted">Original estimate</p>
        <p class="score">${original.total}</p>
        <p>Required coverage ${original.required_coverage}%</p>
      </article>
      <article class="card">
        <p class="muted">Optimized estimate</p>
        <p class="score">${optimized.total}</p>
        <p>Required coverage ${optimized.required_coverage}%</p>
        ${original.total === optimized.total ? `<p class="muted">${escapeHtml(result.optimized.score_note || "The optimized resume scores the same because no grounded improvement changed a scored field.")}</p>` : ""}
      </article>
    </section>
    <section class="card" style="margin-top:16px">
      <h2>Score breakdown</h2>
      <div class="bars">${bars}</div>
      <p class="muted">${escapeHtml(optimized.disclaimer)}</p>
      <p><strong>Missing required:</strong> ${escapeHtml((optimized.missing_required || []).join(", ") || "None")}</p>
      <p><strong>Missing preferred:</strong> ${escapeHtml((optimized.missing_preferred || []).join(", ") || "None")}</p>
      <p><strong>Vague language:</strong> ${escapeHtml((optimized.vague_language || []).join(", ") || "None")}</p>
    </section>
    <section class="card" style="margin-top:16px">
      <h2>Formatted preview</h2>
      ${previewStatus()}
      ${state.previewUrl ? `<iframe class="pdf-preview" title="Resume preview" src="${state.previewUrl}"></iframe>` : `<div class="preview" id="optimized-preview">${escapeHtml(result.optimized.markdown)}</div>`}
    </section>
    <section class="grid-2" style="margin-top:16px">
      <article class="card"><h2>Original</h2><div class="preview rendered">${renderMarkdown(result.original.markdown)}</div></article>
      <article class="card"><h2>Optimized</h2><div class="preview rendered">${renderMarkdown(result.optimized.markdown)}</div></article>
    </section>
    <section class="card" style="margin-top:16px">
      <h2>Review changes</h2>
      <div class="diff">${changes || `<p>${escapeHtml(result.optimized.changes_message || "No wording changes were needed. Your bullets already match the job description.")}</p>`}</div>
      ${(result.optimized.follow_up_questions || []).length ? `<h3>Follow-up questions</h3><ul>${result.optimized.follow_up_questions.map((q: string) => `<li>${escapeHtml(q)}</li>`).join("")}</ul>` : ""}
      <p>
        <button class="btn" data-download="pdf">Download PDF</button>
        <button class="btn-secondary" data-download="docx">Download DOCX</button>
        <button class="btn-secondary" data-download="md">Markdown</button>
        <button class="btn-secondary" data-download="txt">TXT</button>
      </p>
    </section>
  `;
}

function previewStatus(): string {
  const preview = state.preview;
  if (!preview) return `<p class="muted">Preparing a validated preview…</p>`;
  const passed = Boolean(preview.validation?.passed);
  const pages = preview.page_count || preview.validation?.page_count || 0;
  const issues = (preview.validation?.issues || []).join(" ");
  return `<p class="${passed ? "ok" : "error"}" role="status">${pages} page${pages === 1 ? "" : "s"} · ${
    passed ? "Validation passed" : "Validation found issues"
  }${issues ? ` — ${escapeHtml(issues)}` : ""}${passed ? "" : ". Formatting is not claimed to be perfect."}</p>`;
}

function resumeInputs(includeFile = true): string {
  const reuse = state.resumeLocked && (state.resume || state.resumeText)
    ? `<p class="muted" id="resume-reuse">Using your uploaded resume. <button class="btn-secondary" id="change-resume" type="button">change</button></p>`
    : "";
  return `
    ${reuse}
    ${includeFile ? `<label for="tool-resume-file">Upload resume</label><div class="file-picker"><input id="tool-resume-file" type="file" accept=".pdf,.docx,.txt,.md" /><span>${escapeHtml(state.resumeFileName || "No file chosen")}</span></div>` : ""}
    <label for="tool-resume" style="margin-top:12px">Or paste resume text</label>
    <textarea id="tool-resume" placeholder="Paste your resume">${escapeHtml(state.resumeText)}</textarea>
  `;
}

function loadingState(message: string): string {
  return `<div class="loading-state" role="status" aria-live="polite">
    <p class="loader"><span class="spinner" aria-hidden="true"></span>${escapeHtml(message)}</p>
    <div class="skeleton" aria-hidden="true">
      <span></span><span></span><span></span>
    </div>
  </div>`;
}

function setActionButtonsDisabled(disabled: boolean): void {
  document.querySelectorAll<HTMLButtonElement>("#tailor-btn, #run-analyze, #run-summary, #run-bullets, #run-linkedin, #run-chat, #run-match, #run-gap, #run-cover, #run-interview").forEach((button) => {
    button.disabled = disabled;
  });
}

function showToolLoading(message: string): void {
  setActionButtonsDisabled(true);
  const error = document.getElementById("tool-error");
  if (error) error.textContent = "";
  const output = document.getElementById("tool-output");
  if (output) output.innerHTML = "";
  let host = document.getElementById("tool-loading");
  if (!host) {
    host = document.createElement("div");
    host.id = "tool-loading";
    output?.before(host);
  }
  host.innerHTML = loadingState(message);
}

function showOptimizeLoading(message: string): void {
  setActionButtonsDisabled(true);
  let host = document.getElementById("optimize-loading");
  if (!host) {
    host = document.createElement("div");
    host.id = "optimize-loading";
    document.getElementById("tailor-btn")?.parentElement?.after(host);
  }
  host.innerHTML = loadingState(message);
}

function toolChrome(): string {
  return `
    <div id="tool-loading">${state.toolBusy ? loadingState(state.toolBusyLabel || "Working…") : ""}</div>
    ${state.toolError ? `<p class="error" id="tool-error" role="alert">${escapeHtml(state.toolError)} <button class="btn-secondary" id="tool-retry" type="button">Retry</button></p>` : `<p class="error" id="tool-error" role="alert"></p>`}
    <div id="tool-output">${state.toolResult && !state.toolBusy ? renderToolResult() : ""}</div>
  `;
}

function simpleToolPage(title: string, body: string): string {
  return `<section class="page"><h1>${title}</h1>${body}${toolChrome()}</section>`;
}

function templatesPage(): string {
  if (state.metaLoading) {
    return `<section class="page"><h1>Templates</h1><p class="loader" role="status"><span class="spinner" aria-hidden="true"></span>Loading templates…</p></section>`;
  }
  const templates = state.meta?.templates || [];
  if (state.metaError || !templates.length) {
    return `<section class="page"><h1>Templates</h1><p class="error" role="alert">${escapeHtml(state.metaError || "Templates could not be loaded.")}</p><p><button class="btn" id="retry-meta" type="button">Retry</button></p></section>`;
  }
  return `<section class="page"><h1>Templates</h1><p class="muted">Preview a layout, then use it for optimization and export.</p><div class="grid-3">${templates
    .map((item: any) => {
      const selected = item.id === state.templateId;
      return `<article class="card template-card ${selected ? "selected" : ""}" data-template-card="${escapeHtml(item.id)}">
        <img class="template-thumb" src="/api/templates/${encodeURIComponent(item.id)}/preview.png" alt="${escapeHtml(item.name)} preview" />
        <h3>${escapeHtml(item.name)}</h3>
        <p>${escapeHtml(item.description)}</p>
        <div class="template-actions">
          <button class="btn" data-use-template="${escapeHtml(item.id)}" type="button">Use this template</button>
          <a class="btn-secondary" href="/api/templates/${encodeURIComponent(item.id)}/sample.pdf">Download sample PDF</a>
        </div>
      </article>`;
    })
    .join("")}</div></section>`;
}

function parseMaybeJson(value: unknown): any {
  if (typeof value !== "string") return value;
  const trimmed = value.trim().replace(/^```(?:json)?/i, "").replace(/```$/, "").trim();
  try {
    return JSON.parse(trimmed);
  } catch {
    return value;
  }
}

function normalizeQuestions(payload: any): { category: string; items: { question: string; why: string; answer_points: string[] }[] }[] {
  const root = parseMaybeJson(payload?.questions ?? payload);
  const groups: { category: string; items: { question: string; why: string; answer_points: string[] }[] }[] = [];
  const take = (category: string, value: any) => {
    const list = Array.isArray(value) ? value : value ? [value] : [];
    const items = list
      .map((item: any) => {
        if (typeof item === "string") {
          return { question: item, why: `This ${category} question checks evidence already on the resume.`, answer_points: ["Answer with facts from the uploaded resume."] };
        }
        if (item && typeof item === "object") {
          return {
            question: String(item.question || item.text || item.prompt || ""),
            why: String(item.why || item.reason || `This ${category} question checks resume evidence.`),
            answer_points: Array.isArray(item.answer_points) ? item.answer_points.map(String) : item.answer_points ? [String(item.answer_points)] : ["Use only details from the resume."],
          };
        }
        return null;
      })
      .filter((item: { question: string; why: string; answer_points: string[] } | null): item is { question: string; why: string; answer_points: string[] } => Boolean(item && item.question));
    if (items.length) groups.push({ category, items });
  };
  if (Array.isArray(root)) take("questions", root);
  else if (root && typeof root === "object") {
    Object.entries(root).forEach(([key, value]) => {
      if (["llm_used", "llm_notice", "validation_issues"].includes(key)) return;
      take(key.replaceAll("_", " "), value);
    });
  }
  return groups;
}

function chips(items: string[], kind: "matched" | "missing"): string {
  if (!items.length) return `<p class="muted">None</p>`;
  return `<div class="chips">${items.map((item) => `<span class="chip ${kind}">${escapeHtml(item)}</span>`).join("")}</div>`;
}

function meter(percent: number): string {
  const value = Math.max(0, Math.min(100, Number(percent) || 0));
  return `<div class="meter" aria-label="Match ${value}%"><span style="width:${value}%"></span></div><p>${value}% match</p>`;
}

function renderMatchCard(item: any): string {
  const matched = item.matched_required || item.score?.matched_required || [];
  const missing = item.missing_required || item.score?.missing_required || [];
  const title = String(item.title || `Job ${(item.index || 0) + 1}`).replace(/^(job\s*title|title|role)\s*:\s*/i, "");
  const education = (item.education_requirements || [])
    .map((row: any) => `<li>Education requirement: ${escapeHtml(row.status)} — ${escapeHtml(row.requirement)}</li>`)
    .join("");
  return `<article class="card match-card"><h3>${escapeHtml(title)}</h3>
    ${meter(item.match_percent ?? item.score?.total ?? 0)}
    <p><strong>Matched</strong></p>${chips(matched, "matched")}
    <p><strong>Missing</strong></p>${chips(missing, "missing")}
    ${education ? `<h4>Education</h4><ul>${education}</ul>` : ""}</article>`;
}

function renderGapResult(data: any): string {
  const education = (data.education_requirements || [])
    .map((item: any) => `<li>Education requirement: ${escapeHtml(item.status)} — ${escapeHtml(item.requirement)}</li>`)
    .join("");
  const priorities = (data.learning_priorities || [])
    .map(
      (item: any) => `<li><span class="badge ${escapeHtml(item.priority || "medium")}">${escapeHtml(item.priority || "medium")}</span> ${escapeHtml(item.skill)} — ${escapeHtml(item.note || "")}</li>`,
    )
    .join("");
  return `<article class="card"><h2>Skills gap</h2>
    <p><strong>Matched</strong></p>${chips(data.matched_required || [], "matched")}
    <p><strong>Missing</strong></p>${chips(data.missing || [], "missing")}
    ${education ? `<h3>Education</h3><ul>${education}</ul>` : ""}
    <h3>Learning priorities</h3>
    <ul class="priority-list">${priorities || "<li>No skill gaps found.</li>"}</ul>
    <p class="note">${escapeHtml(data.disclaimer || "")}</p></article>`;
}

function aiBanner(data: any): string {
  const provider = String(data?.ai_provider || "");
  const tag = provider === "groq" ? "AI: Groq" : provider === "gemini" ? "AI: Gemini" : "";
  const tagHtml = tag ? `<p class="ai-tag">${escapeHtml(tag)}</p>` : "";
  if (!data?.llm_notice) return tagHtml;
  if (data.llm_used === false || (!data.llm_used && !provider)) {
    return `${tagHtml}<div class="banner" role="status"><p>${escapeHtml(String(data.llm_notice))}</p><button class="btn" id="retry-ai" type="button">Retry with AI</button></div>`;
  }
  return `${tagHtml}<p class="muted" role="status">${escapeHtml(String(data.llm_notice))}</p>`;
}

function renderToolResult(): string {
  const data = state.toolResult;
  const notice = aiBanner(data);
  if (state.toolKind === "interview") {
    const groups = normalizeQuestions(data);
    const copy = groups
      .map((group) => `${group.category}\n${group.items.map((item) => `- ${item.question}`).join("\n")}`)
      .join("\n\n");
    return `${notice}<p><button class="btn-secondary" id="copy-questions" type="button">Copy all</button></p>
      <div class="question-groups">${groups
        .map(
          (group) => `<section class="card"><h2>${escapeHtml(group.category.replace(/\b\w/g, (letter) => letter.toUpperCase()))}</h2>${group.items
            .map(
              (item) => `<details class="question-card" open><summary>${escapeHtml(item.question)}</summary>
              <p><strong>Why this is asked:</strong> ${escapeHtml(item.why)}</p>
              <p><strong>Suggested answer points</strong></p><ul>${item.answer_points.map((point) => `<li>${escapeHtml(point)}</li>`).join("")}</ul>
            </details>`,
            )
            .join("")}</section>`,
        )
        .join("")}</div>
      <textarea id="copy-source" class="hidden">${escapeHtml(copy)}</textarea>`;
  }
  if (state.toolKind === "cover") {
    return `${notice}<article class="card"><h2>Cover letter</h2><div class="preview">${escapeHtml(data.cover_letter || "")}</div>
      <p><button class="btn" id="download-cover-pdf" type="button">Download PDF</button>
      <button class="btn-secondary" id="download-cover-docx" type="button">Download DOCX</button></p></article>`;
  }
  if (state.toolKind === "analyze") {
    return `${notice}<article class="card"><h2>Resume analysis</h2>
      <p>Structure score: ${escapeHtml(String(data.structure_score ?? ""))}</p>
      <p>Missing sections: ${escapeHtml((data.missing_sections || []).join(", ") || "None")}</p>
      <p>Vague language: ${escapeHtml((data.vague_language || []).join(", ") || "None")}</p>
      <ul>${(data.recommendations || []).map((item: string) => `<li>${escapeHtml(item)}</li>`).join("")}</ul></article>`;
  }
  if (state.toolKind === "summary") {
    return `${notice}<article class="card"><h2>Summary</h2><p>${escapeHtml(data.summary || "")}</p></article>`;
  }
  if (state.toolKind === "bullets") {
    const changes = data.changes || [];
    const cards = changes.length
      ? changes
          .map(
            (change: any) => `<article class="card"><p><strong>Before:</strong> ${escapeHtml(change.original || "")}</p>
            <p><strong>After:</strong> ${escapeHtml(change.revised || "")}</p>
            <p class="muted">${escapeHtml(change.rationale || "")}</p></article>`,
          )
          .join("")
      : `<article class="card"><p>No bullet changes were needed.</p></article>`;
    return `${notice}<h2>Enhanced bullets</h2><div class="question-groups">${cards}</div>`;
  }
  if (state.toolKind === "linkedin") {
    return `${notice}<article class="card"><h2>LinkedIn</h2><p><strong>Headline:</strong> ${escapeHtml(data.headline || "")}</p><p>${escapeHtml(data.about || "")}</p>
      <ul>${(data.experience_bullets || []).map((item: string) => `<li>${escapeHtml(item)}</li>`).join("")}</ul></article>`;
  }
  if (state.toolKind === "chat") {
    if (state.toolError || !data?.answer) return notice;
    return `${notice}<article class="card"><h2>Answer</h2><p>${escapeHtml(data.answer)}</p></article>`;
  }
  if (state.toolKind === "match") {
    return `${notice}<div class="match-list">${(data.matches || [])
      .map((item: any) => renderMatchCard(item))
      .join("")}</div>`;
  }
  if (state.toolKind === "gap") {
    return `${notice}${renderGapResult(data)}`;
  }
  return `${notice}<article class="card"><p>The result is ready.</p></article>`;
}

function pageContent(): string {
  switch (currentRoute()) {
    case "/":
      return landing();
    case "/optimize":
      return optimizePage();
    case "/analyze":
      return simpleToolPage(
        "Resume analyzer",
        `<p class="muted">Check structure, vague language, and missing sections without a job description.</p>
         ${resumeInputs()}
         <p><button class="btn" id="run-analyze" ${state.toolBusy ? "disabled" : ""}>Analyze resume</button>
         <button class="btn-secondary" id="run-summary" ${state.toolBusy ? "disabled" : ""}>Generate summary</button>
         <button class="btn-secondary" id="run-bullets" ${state.toolBusy ? "disabled" : ""}>Enhance bullets</button>
         <button class="btn-secondary" id="run-linkedin" ${state.toolBusy ? "disabled" : ""}>LinkedIn optimizer</button></p>
         <textarea id="chat-question" placeholder="Ask the resume quality assistant">${escapeHtml(state.chatQuestion)}</textarea>
         <p><button class="btn-secondary" id="run-chat" ${state.toolBusy ? "disabled" : ""}>Ask</button></p>`,
      );
    case "/match":
      return simpleToolPage(
        "Job match analyzer",
        `${resumeInputs()}
         <textarea id="tool-jds" placeholder="Paste one or more job descriptions, separated by a line with ---">${escapeHtml(state.jd)}</textarea>
         <p><button class="btn" id="run-match" ${state.toolBusy ? "disabled" : ""}>Compare jobs</button>
         <button class="btn-secondary" id="run-gap" ${state.toolBusy ? "disabled" : ""}>Skills gap</button></p>`,
      );
    case "/cover-letter":
      return simpleToolPage(
        "Cover letter generator",
        `${resumeInputs()}
         <textarea id="tool-jd" placeholder="Paste the job description">${escapeHtml(state.jd)}</textarea>
         <label for="recipient-name" style="margin-top:12px">Recipient name (optional)</label>
         <input id="recipient-name" type="text" value="${escapeHtml(state.recipientName)}" />
         <label for="recipient-title" style="margin-top:12px">Recipient title (optional)</label>
         <input id="recipient-title" type="text" value="${escapeHtml(state.recipientTitle)}" />
         <label for="recipient-company" style="margin-top:12px">Company (optional)</label>
         <input id="recipient-company" type="text" value="${escapeHtml(state.recipientCompany)}" />
         <p><button class="btn" id="run-cover" ${state.toolBusy ? "disabled" : ""}>Generate cover letter</button></p>`,
      );
    case "/interview":
      return simpleToolPage(
        "Interview prep",
        `${resumeInputs()}
         <label for="tool-jd" style="margin-top:12px">Job description</label>
         <textarea id="tool-jd" placeholder="Paste the job description">${escapeHtml(state.jd)}</textarea>
         <p><button class="btn" id="run-interview" ${state.toolBusy ? "disabled" : ""}>Prepare questions</button></p>`,
      );
    case "/templates":
      return templatesPage();
    case "/about":
      return `<section class="page"><h1>About</h1><p>Making professional, AI-powered resume assistance accessible to everyone.</p><p>ATS Resume Concierge is free, open source, and usable without an account.</p></section>`;
    case "/docs":
      return `<section class="page"><h1>Documentation</h1><p>See the repository README and <code>docs/</code> folder for setup, API, architecture, and deployment.</p><p>Health check: <code>/api/health</code>. OpenAPI: <code>/api/docs</code>.</p></section>`;
    case "/privacy":
      return `<section class="page"><h1>Privacy policy</h1><p>No accounts are created. Resumes are not stored permanently by default. Optional history stays in your browser IndexedDB and can be deleted.</p><p>When Gemini is configured, resume and job description text is sent to Google Gemini for processing. Email addresses and phone numbers are removed before that request and restored on the rendered resume. API keys never reach the browser.</p><p>Temporary files, if used, are cleaned up automatically.</p></section>`;
    case "/contributing":
      return `<section class="page"><h1>Contributing</h1><p>Read CONTRIBUTING.md in the repository. Please do not submit real candidate resumes in issues.</p></section>`;
    case "/security":
      return `<section class="page"><h1>Security policy</h1><p>Report vulnerabilities privately as described in SECURITY.md. Do not file public issues for undisclosed security problems.</p></section>`;
    default:
      return `<section class="page"><h1>Page not found</h1><p>That page does not exist. <a href="/" data-link>Return home</a>.</p></section>`;
  }
}

async function refreshHistory(): Promise<void> {
  const target = document.getElementById("history-list");
  if (!target) return;
  const items = await listHistory();
  target.innerHTML = items.length
    ? items.map((item) => `<p>${escapeHtml(item.createdAt)} — ${escapeHtml(item.title)}</p>`).join("")
    : "No local history yet.";
}

async function runOptimize(): Promise<void> {
  captureForm();
  const resumeFile = (document.getElementById("resume-file") as HTMLInputElement | null)?.files?.[0] || null;
  const resumeText = state.resumeText;
  const jdFile = (document.getElementById("jd-file") as HTMLInputElement | null)?.files?.[0] || null;
  const jdText = state.jd;
  const templateId = state.templateId;
  state.lastAiActionByPage["/optimize"] = "optimize";
  state.error = "";
  state.busy = true;
  state.progress = 5;
  state.progressMessage = "Optimizing your resume…";
  showOptimizeLoading(state.progressMessage);
  try {
    if (!resumeFile && !resumeText.trim()) throw new Error("Upload or paste a resume.");
    if (!jdFile && !jdText.trim()) throw new Error("Upload or paste a job description.");
    const parsed = await parseResume(resumeFile, resumeText);
    state.resume = parsed.resume;
    state.resumeMarkdown = parsed.markdown;
    state.resumeText = plainResumeText(parsed) || resumeText;
    fillTextarea("resume-text", state.resumeText);
    state.resumeLocked = true;
    persistResume();
    const jd = await parseJd(jdFile, jdText);
    state.jd = jd.text;
    fillTextarea("jd-text", state.jd);
    persistResume();
    const started = await startOptimize(state.resume, state.jd, templateId);
    let delay = 1000;
    for (;;) {
      let job: any;
      try {
        job = await pollJob(started.job_id);
      } catch (error) {
        if (error instanceof Error && (error as Error & { transient?: boolean }).transient) {
          state.progressMessage = "Still working. Checking again shortly.";
          showOptimizeLoading(state.progressMessage);
          await new Promise((resolve) => setTimeout(resolve, delay));
          delay = Math.min(3000, delay + 500);
          continue;
        }
        throw error;
      }
      state.progress = job.percent;
      state.progressMessage = job.message || "Optimizing your resume…";
      showOptimizeLoading(state.progressMessage);
      const bar = document.querySelector(".progress > span") as HTMLElement | null;
      if (bar) bar.style.width = `${state.progress}%`;
      if (job.status === "completed") {
        state.result = job.result;
        try {
          state.preview = await previewResume(job.result.optimized.resume, templateId);
          if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
          state.previewUrl = pdfBlobUrl(state.preview.pdf_base64);
        } catch {
          state.preview = { page_count: 0, validation: { passed: false, issues: ["Preview could not be validated."] } };
        }
        await saveHistory({
          id: started.job_id,
          createdAt: new Date().toISOString(),
          title: state.resume?.contact?.name || "Resume optimization",
          payload: { score: job.result.optimized.score.total },
        });
        break;
      }
      if (job.status === "failed") throw new Error(job.error || job.message);
      await new Promise((resolve) => setTimeout(resolve, delay));
      delay = Math.min(3000, delay + 500);
    }
  } catch (error) {
    state.error = error instanceof Error ? error.message : "Something went wrong.";
  } finally {
    state.busy = false;
    render();
  }
}

function bind(): void {
  document.querySelectorAll("[data-link]").forEach((node) => {
    node.addEventListener("click", (event) => {
      event.preventDefault();
      navigate((node as HTMLAnchorElement).getAttribute("href") || "/");
    });
  });
  document.querySelectorAll("[data-go]").forEach((node) => {
    node.addEventListener("click", () => navigate((node as HTMLElement).dataset.go || "/"));
  });
  document.getElementById("appearance-toggle")?.addEventListener("click", () => {
    appearanceOpen = !appearanceOpen;
    if (appearanceOpen) loadFontPreviews();
    render();
    if (appearanceOpen) document.getElementById("appearance-search")?.focus();
  });
  document.getElementById("appearance-close")?.addEventListener("click", closeAppearance);
  document.getElementById("appearance-done")?.addEventListener("click", closeAppearance);
  document.getElementById("appearance-reset")?.addEventListener("click", () => {
    resetAppearance();
    appearanceQuery = "";
    appearanceCategory = "all";
    render();
    document.getElementById("appearance-search")?.focus();
  });
  document.getElementById("appearance-overlay")?.addEventListener("click", (event) => {
    if (event.target === event.currentTarget) closeAppearance();
  });
  document.getElementById("appearance-search")?.addEventListener("input", (event) => {
    appearanceQuery = (event.target as HTMLInputElement).value;
    const caret = (event.target as HTMLInputElement).selectionStart ?? appearanceQuery.length;
    render();
    const search = document.getElementById("appearance-search") as HTMLInputElement | null;
    search?.focus();
    search?.setSelectionRange(caret, caret);
  });
  document.querySelectorAll<HTMLButtonElement>("[data-category]").forEach((node) => {
    node.addEventListener("click", () => {
      appearanceCategory = (node.dataset.category as ThemeFilter) || "all";
      render();
      document.querySelector<HTMLButtonElement>(`[data-category="${appearanceCategory}"]`)?.focus();
    });
  });
  document.querySelectorAll<HTMLButtonElement>("[data-theme-id]").forEach((node) => {
    node.addEventListener("click", () => {
      const next = applyTheme(node.dataset.themeId || "");
      persistTheme(next);
      render();
      document.querySelector<HTMLButtonElement>(`[data-theme-id="${next}"]`)?.focus();
    });
  });
  document.querySelectorAll<HTMLButtonElement>("[data-font-id]").forEach((node) => {
    node.addEventListener("click", () => {
      const next = applyFont(node.dataset.fontId || DEFAULT_FONT);
      persistFont(next);
      render();
      document.querySelector<HTMLButtonElement>(`[data-font-id="${next}"]`)?.focus();
    });
    node.addEventListener("mouseenter", () => {
      const preview = document.querySelector<HTMLElement>(".appearance-font-preview");
      if (preview) preview.style.fontFamily = getFont(node.dataset.fontId || DEFAULT_FONT).family;
    });
    node.addEventListener("mouseleave", () => {
      const preview = document.querySelector<HTMLElement>(".appearance-font-preview");
      if (preview) preview.style.fontFamily = currentFont().family;
    });
  });
  document.querySelector<HTMLElement>(".appearance-panel")?.addEventListener("keydown", (event) => {
    if (event.key !== "Tab") return;
    const panel = event.currentTarget as HTMLElement;
    const focusable = [...panel.querySelectorAll<HTMLElement>("button, input, [href], select, textarea")].filter(
      (node) => !node.hasAttribute("disabled"),
    );
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
  document.getElementById("tailor-btn")?.addEventListener("click", () => void runOptimize());
  document.getElementById("retry-ai")?.addEventListener("click", () => {
    const route = currentRoute();
    const action = state.lastAiActionByPage[route] || (route === "/optimize" ? "optimize" : state.toolKind);
    if (action === "optimize" || route === "/optimize") {
      void runOptimize();
      return;
    }
    const map: Record<string, string> = {
      interview: "run-interview",
      cover: "run-cover",
      analyze: "run-analyze",
      match: "run-match",
      gap: "run-gap",
      bullets: "run-bullets",
      linkedin: "run-linkedin",
      chat: "run-chat",
      summary: "run-summary",
    };
    document.getElementById(map[action] || "")?.click();
  });
  document.querySelectorAll<HTMLTextAreaElement>("#resume-text, #jd-text, #tool-resume, #tool-jd, #tool-jds").forEach((el) => {
    el.addEventListener("input", () => {
      el.dataset.hydrated = "1";
    });
  });
  const showFileName = (inputId: string, assign: (file: File) => void) => {
    document.getElementById(inputId)?.addEventListener("change", (event) => {
      const file = (event.target as HTMLInputElement).files?.[0];
      if (!file) return;
      assign(file);
      const span = (event.target as HTMLElement).parentElement?.querySelector("span");
      if (span) span.textContent = file.name;
    });
  };
  showFileName("resume-file", (file) => {
    state.resumeFile = file;
    state.resumeFileName = file.name;
  });
  showFileName("jd-file", (file) => {
    state.jdFileName = file.name;
  });
  showFileName("tool-resume-file", (file) => {
    state.resumeFile = file;
    state.resumeFileName = file.name;
  });
  document.querySelectorAll("[data-download]").forEach((node) => {
    node.addEventListener("click", () => {
      const format = (node as HTMLElement).dataset.download || "pdf";
      captureForm();
      void downloadExport(state.result.optimized.resume, state.templateId, format);
    });
  });
  document.getElementById("clear-history")?.addEventListener("click", async () => {
    await clearHistory();
    await refreshHistory();
  });
  document.getElementById("export-history")?.addEventListener("click", async () => {
    const blob = new Blob([await exportHistory()], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "ats-resume-history.json";
    link.click();
    URL.revokeObjectURL(url);
  });
  document.getElementById("import-history")?.addEventListener("click", () => {
    document.getElementById("history-file")?.click();
  });
  document.getElementById("history-file")?.addEventListener("change", async (event) => {
    const file = (event.target as HTMLInputElement).files?.[0];
    if (!file) return;
    await importHistory(await file.text());
    await refreshHistory();
  });

  const resumePayload = async () => {
    captureForm();
    const file = state.resumeFile || (document.getElementById("tool-resume-file") as HTMLInputElement | null)?.files?.[0] || null;
    if (state.resumeLocked && state.resume && !file) return { resume: state.resume, resume_text: state.resumeText };
    if (!file && !state.resumeText.trim() && !state.resume) throw new Error("Upload or paste a resume.");
    const parsed = await parseResume(file, state.resumeText);
    state.resume = parsed.resume;
    state.resumeMarkdown = parsed.markdown;
    state.resumeText = plainResumeText(parsed) || state.resumeText;
    fillTextarea("tool-resume", state.resumeText);
    state.resumeLocked = true;
    persistResume();
    return { resume: parsed.resume, resume_text: state.resumeText || parsed.markdown };
  };

  const runTool = async (kind: string, label: string, work: () => Promise<any>) => {
    if (state.toolBusy) return;
    captureForm();
    state.toolKind = kind;
    state.lastAiActionByPage[currentRoute()] = kind;
    state.toolBusy = true;
    state.toolBusyLabel = label;
    state.toolError = "";
    state.toolResult = null;
    showToolLoading(label);
    try {
      state.toolResult = await work();
    } catch (error) {
      state.toolError = error instanceof Error ? error.message : "Request failed";
      state.toolResult = null;
    } finally {
      state.toolBusy = false;
      state.toolBusyLabel = "";
      render();
    }
  };

  document.getElementById("change-resume")?.addEventListener("click", () => {
    state.resumeLocked = false;
    state.resumeFile = null;
    state.resumeFileName = "";
    render();
  });
  document.getElementById("tool-retry")?.addEventListener("click", () => {
    const map: Record<string, string> = {
      interview: "run-interview",
      cover: "run-cover",
      analyze: "run-analyze",
      match: "run-match",
      gap: "run-gap",
      bullets: "run-bullets",
      linkedin: "run-linkedin",
      chat: "run-chat",
      summary: "run-summary",
    };
    document.getElementById(map[state.toolKind] || "")?.dispatchEvent(new Event("click"));
  });
  document.getElementById("retry-meta")?.addEventListener("click", () => void loadMeta());
  document.querySelectorAll("[data-use-template]").forEach((node) => {
    node.addEventListener("click", () => {
      persistTemplate((node as HTMLElement).dataset.useTemplate || "professional_classic");
      navigate("/optimize");
    });
  });
  document.getElementById("copy-questions")?.addEventListener("click", async () => {
    const source = (document.getElementById("copy-source") as HTMLTextAreaElement | null)?.value || "";
    await navigator.clipboard.writeText(source);
  });
  document.getElementById("download-cover-pdf")?.addEventListener("click", () => {
    void downloadCover(state.toolResult?.cover_letter || "", state.resume?.contact?.name || null, "pdf", state.resume, {
      recipient_name: state.recipientName,
      recipient_title: state.recipientTitle,
      organization: state.recipientCompany,
    });
  });
  document.getElementById("download-cover-docx")?.addEventListener("click", () => {
    void downloadCover(state.toolResult?.cover_letter || "", state.resume?.contact?.name || null, "docx", state.resume, {
      recipient_name: state.recipientName,
      recipient_title: state.recipientTitle,
      organization: state.recipientCompany,
    });
  });

  document.getElementById("run-analyze")?.addEventListener("click", () => {
    void runTool("analyze", "Analyzing your resume…", async () => {
      const payload = await resumePayload();
      return postJson("/api/analyze", { text: payload.resume_text || state.resumeMarkdown });
    });
  });
  document.getElementById("run-summary")?.addEventListener("click", () => {
    void runTool("summary", "Generating your summary…", async () => {
      const payload = await resumePayload();
      return postJson("/api/summary", { text: payload.resume_text || state.resumeMarkdown });
    });
  });
  document.getElementById("run-bullets")?.addEventListener("click", () => {
    void runTool("bullets", "Enhancing your bullets…", async () => {
      const payload = await resumePayload();
      return postJson("/api/enhance-bullets", { text: payload.resume_text || state.resumeMarkdown });
    });
  });
  document.getElementById("run-linkedin")?.addEventListener("click", () => {
    void runTool("linkedin", "Optimizing your LinkedIn profile…", async () => {
      const payload = await resumePayload();
      return postJson("/api/linkedin", { text: payload.resume_text || state.resumeMarkdown });
    });
  });
  document.getElementById("run-chat")?.addEventListener("click", () => {
    void runTool("chat", "Answering from your resume…", async () => {
      const payload = await resumePayload();
      const question = state.chatQuestion.trim();
      if (!question) throw new Error("Enter a question.");
      return postJson("/api/chat", { resume_text: payload.resume_text || state.resumeMarkdown, question });
    });
  });
  document.getElementById("run-match")?.addEventListener("click", () => {
    void runTool("match", "Comparing your resume with these jobs…", async () => {
      const payload = await resumePayload();
      const raw = state.jd;
      const job_descriptions = raw.split(/\n---\n/).map((item: string) => item.trim()).filter(Boolean);
      return postJson("/api/match", { resume_text: payload.resume_text || state.resumeMarkdown, job_descriptions });
    });
  });
  document.getElementById("run-gap")?.addEventListener("click", () => {
    void runTool("gap", "Checking your skills gap…", async () => {
      const payload = await resumePayload();
      const jd = (state.jd.split(/\n---\n/)[0] || "").trim();
      return postJson("/api/skills-gap", { resume: payload.resume, resume_text: payload.resume_text, job_description: jd });
    });
  });
  document.getElementById("run-cover")?.addEventListener("click", () => {
    void runTool("cover", "Generating your cover letter…", async () => {
      const payload = await resumePayload();
      const job_description = state.jd;
      return postJson("/api/cover-letter", { resume: payload.resume, resume_text: payload.resume_text, job_description });
    });
  });
  document.getElementById("run-interview")?.addEventListener("click", () => {
    void runTool("interview", "Generating interview questions…", async () => {
      const payload = await resumePayload();
      const job_description = state.jd;
      if (!job_description.trim()) throw new Error("Paste a job description.");
      return postJson("/api/interview", { resume: payload.resume, resume_text: payload.resume_text, job_description });
    });
  });
  void refreshHistory();
}

function render(): void {
  const root = document.getElementById("app");
  if (!root) return;
  captureForm();
  root.innerHTML = layout(pageContent());
  bind();
  markHydratedFields();
}

async function loadMeta(): Promise<void> {
  state.metaLoading = true;
  state.metaError = "";
  render();
  try {
    state.meta = await getMeta();
  } catch (error) {
    state.meta = { templates: [], gemini_configured: false };
    state.metaError = error instanceof Error ? error.message : "Templates could not be loaded.";
  } finally {
    state.metaLoading = false;
    render();
  }
}

function closeAppearance(): void {
  if (!appearanceOpen) return;
  appearanceOpen = false;
  render();
  document.getElementById("appearance-toggle")?.focus();
}

async function boot(): Promise<void> {
  applyTheme(readStoredTheme());
  applyFont(readStoredFont());
  state.templateId = localStorage.getItem("templateId") || state.templateId || "professional_classic";
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeAppearance();
  });
  window.addEventListener("popstate", () => {
    captureForm();
    persistResume();
    render();
  });
  render();
  await loadMeta();
}

void boot();
