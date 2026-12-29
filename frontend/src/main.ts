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
  resumeText: savedSession?.text || "",
  jd: "",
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
};

function persistResume(): void {
  sessionStorage.setItem(
    "ats-session-resume",
    JSON.stringify({ resume: state.resume, markdown: state.resumeMarkdown, text: state.resumeText }),
  );
}

function persistTemplate(id: string): void {
  state.templateId = id;
  localStorage.setItem("templateId", id);
}

function captureForm(): void {
  const resumeText = document.getElementById("resume-text") as HTMLTextAreaElement | null;
  const toolResume = document.getElementById("tool-resume") as HTMLTextAreaElement | null;
  const jdText = document.getElementById("jd-text") as HTMLTextAreaElement | null;
  const toolJd = document.getElementById("tool-jd") as HTMLTextAreaElement | null;
  const toolJds = document.getElementById("tool-jds") as HTMLTextAreaElement | null;
  const template = document.getElementById("template") as HTMLSelectElement | null;
  if (resumeText) state.resumeText = resumeText.value;
  if (toolResume) state.resumeText = toolResume.value;
  if (jdText) state.jd = jdText.value;
  if (toolJd) state.jd = toolJd.value;
  if (toolJds) state.jd = toolJds.value;
  if (template) persistTemplate(template.value);
}

function theme(): string {
  return localStorage.getItem("theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
}

function applyTheme(value: string): void {
  document.documentElement.dataset.theme = value;
  localStorage.setItem("theme", value);
}

function currentRoute(): Route | "/not-found" {
  const path = location.pathname as Route;
  const known: Route[] = ["/", "/optimize", "/analyze", "/match", "/cover-letter", "/interview", "/templates", "/about", "/docs", "/privacy", "/contributing", "/security"];
  return known.includes(path) ? path : "/not-found";
}

function navigate(path: string): void {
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
          <button class="theme-btn" id="theme-toggle" type="button">${theme() === "dark" ? "Light mode" : "Dark mode"}</button>
        </nav>
      </header>
      <main id="main">${content}</main>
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
          <input id="resume-file" type="file" accept=".pdf,.docx,.txt,.md" />
          <label for="resume-text" style="margin-top:12px">Or paste resume text</label>
          <textarea id="resume-text" placeholder="Paste your resume">${escapeHtml(state.resumeText)}</textarea>
        </div>
        <div class="panel" style="padding:16px">
          <label for="jd-file">Upload job description</label>
          <input id="jd-file" type="file" accept=".pdf,.docx,.txt,.md" />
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
      ${state.busy ? `<p>${escapeHtml(state.progressMessage)}</p><div class="progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${state.progress}"><span style="width:${state.progress}%"></span></div>` : ""}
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
  const notice = result.llm_notice
    ? `<p class="muted" role="status">${escapeHtml(result.llm_notice)}</p>`
    : "";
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
      <article class="card"><h2>Original</h2><div class="preview">${escapeHtml(result.original.markdown)}</div></article>
      <article class="card"><h2>Optimized</h2><div class="preview">${escapeHtml(result.optimized.markdown)}</div></article>
    </section>
    <section class="card" style="margin-top:16px">
      <h2>Review changes</h2>
      <div class="diff">${changes || "<p>No wording changes were needed.</p>"}</div>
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
  if (state.resumeLocked && (state.resume || state.resumeText)) {
    return `<p class="muted" id="resume-reuse">Using your uploaded resume. <button class="btn-secondary" id="change-resume" type="button">change</button></p>`;
  }
  return `
    ${includeFile ? `<label for="tool-resume-file">Upload resume</label><input id="tool-resume-file" type="file" accept=".pdf,.docx,.txt,.md" />` : ""}
    <label for="tool-resume" style="margin-top:12px">Or paste resume text</label>
    <textarea id="tool-resume" placeholder="Paste your resume">${escapeHtml(state.resumeText)}</textarea>
  `;
}

function toolChrome(): string {
  return `
    ${state.toolBusy ? `<p class="loader" role="status"><span class="spinner" aria-hidden="true"></span>${escapeHtml(state.toolBusyLabel || "Working…")}</p>` : ""}
    ${state.toolError ? `<p class="error" id="tool-error" role="alert">${escapeHtml(state.toolError)} <button class="btn-secondary" id="tool-retry" type="button">Retry</button></p>` : `<p class="error" id="tool-error" role="alert"></p>`}
    <div id="tool-output">${state.toolResult ? renderToolResult() : ""}</div>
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
        <p>
          <button class="btn" data-use-template="${escapeHtml(item.id)}" type="button">Use this template</button>
          <a class="btn-secondary" href="/api/templates/${encodeURIComponent(item.id)}/sample.pdf">Download sample PDF</a>
        </p>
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

function renderToolResult(): string {
  const data = state.toolResult;
  const notice = data?.llm_notice ? `<p class="muted" role="status">${escapeHtml(String(data.llm_notice))}</p>` : "";
  if (state.toolKind === "interview") {
    const groups = normalizeQuestions(data);
    const copy = groups
      .map((group) => `${group.category}\n${group.items.map((item) => `- ${item.question}`).join("\n")}`)
      .join("\n\n");
    return `${notice}<p><button class="btn-secondary" id="copy-questions" type="button">Copy all</button></p>
      <div class="question-groups">${groups
        .map(
          (group) => `<section class="card"><h2>${escapeHtml(group.category)}</h2>${group.items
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
    return `${notice}<article class="card"><h2>Enhanced bullets</h2><div class="preview">${escapeHtml(data.markdown || "")}</div></article>`;
  }
  if (state.toolKind === "linkedin") {
    return `${notice}<article class="card"><h2>LinkedIn</h2><p><strong>Headline:</strong> ${escapeHtml(data.headline || "")}</p><p>${escapeHtml(data.about || "")}</p>
      <ul>${(data.experience_bullets || []).map((item: string) => `<li>${escapeHtml(item)}</li>`).join("")}</ul></article>`;
  }
  if (state.toolKind === "chat") {
    return `${notice}<article class="card"><h2>Answer</h2><p>${escapeHtml(data.answer || "")}</p></article>`;
  }
  if (state.toolKind === "match") {
    return `${notice}<div class="grid-2">${(data.matches || [])
      .map(
        (item: any) => `<article class="card"><h3>${escapeHtml(item.title || `Job ${item.index + 1}`)}</h3>
        <p class="score">${escapeHtml(String(item.score?.total ?? ""))}</p>
        <p>Missing required: ${escapeHtml((item.missing_required || []).join(", ") || "None")}</p></article>`,
      )
      .join("")}</div>`;
  }
  if (state.toolKind === "gap") {
    return `${notice}<article class="card"><h2>Skills gap</h2>
      <p>Matched: ${escapeHtml((data.matched_required || []).join(", ") || "None")}</p>
      <ul>${(data.learning_priorities || []).map((item: any) => `<li>${escapeHtml(item.skill)} — ${escapeHtml(item.note || "")}</li>`).join("")}</ul>
      <p class="muted">${escapeHtml(data.disclaimer || "")}</p></article>`;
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
         <textarea id="chat-question" placeholder="Ask the resume quality assistant"></textarea>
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
  state.error = "";
  state.busy = true;
  state.progress = 5;
  state.progressMessage = "Reading your documents";
  render();
  try {
    if (!resumeFile && !resumeText.trim()) throw new Error("Upload or paste a resume.");
    if (!jdFile && !jdText.trim()) throw new Error("Upload or paste a job description.");
    const parsed = await parseResume(resumeFile, resumeText);
    state.resume = parsed.resume;
    state.resumeMarkdown = parsed.markdown;
    state.resumeLocked = true;
    persistResume();
    const jd = await parseJd(jdFile, jdText);
    state.jd = jd.text;
    const started = await startOptimize(state.resume, state.jd, templateId);
    let delay = 1000;
    for (;;) {
      let job: any;
      try {
        job = await pollJob(started.job_id);
      } catch (error) {
        if (error instanceof Error && (error as Error & { transient?: boolean }).transient) {
          state.progressMessage = "Still working. Checking again shortly.";
          render();
          await new Promise((resolve) => setTimeout(resolve, delay));
          delay = Math.min(3000, delay + 500);
          continue;
        }
        throw error;
      }
      state.progress = job.percent;
      state.progressMessage = job.message;
      render();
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
  document.getElementById("theme-toggle")?.addEventListener("click", () => {
    applyTheme(theme() === "dark" ? "light" : "dark");
    render();
  });
  document.getElementById("tailor-btn")?.addEventListener("click", () => void runOptimize());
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
    const file = (document.getElementById("tool-resume-file") as HTMLInputElement | null)?.files?.[0] || null;
    if (state.resumeLocked && state.resume) return { resume: state.resume, resume_text: state.resumeText };
    if (!file && !state.resumeText.trim() && !state.resume) throw new Error("Upload or paste a resume.");
    const parsed = await parseResume(file, state.resumeText);
    state.resume = parsed.resume;
    state.resumeMarkdown = parsed.markdown;
    state.resumeLocked = true;
    persistResume();
    return { resume: parsed.resume, resume_text: state.resumeText || parsed.markdown };
  };

  const runTool = async (kind: string, label: string, work: () => Promise<any>) => {
    if (state.toolBusy) return;
    state.toolKind = kind;
    state.toolBusy = true;
    state.toolBusyLabel = label;
    state.toolError = "";
    render();
    try {
      state.toolResult = await work();
    } catch (error) {
      state.toolError = error instanceof Error ? error.message : "Request failed";
    } finally {
      state.toolBusy = false;
      state.toolBusyLabel = "";
      render();
    }
  };

  document.getElementById("change-resume")?.addEventListener("click", () => {
    state.resumeLocked = false;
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
    void downloadCover(state.toolResult?.cover_letter || "", state.resume?.contact?.name || null, "pdf", state.resume);
  });
  document.getElementById("download-cover-docx")?.addEventListener("click", () => {
    void downloadCover(state.toolResult?.cover_letter || "", state.resume?.contact?.name || null, "docx", state.resume);
  });

  document.getElementById("run-analyze")?.addEventListener("click", () => {
    void runTool("analyze", "Analyzing resume…", async () => {
      const payload = await resumePayload();
      return postJson("/api/analyze", { text: payload.resume_text || state.resumeMarkdown });
    });
  });
  document.getElementById("run-summary")?.addEventListener("click", () => {
    void runTool("summary", "Generating summary…", async () => {
      const payload = await resumePayload();
      return postJson("/api/summary", { text: payload.resume_text || state.resumeMarkdown });
    });
  });
  document.getElementById("run-bullets")?.addEventListener("click", () => {
    void runTool("bullets", "Enhancing bullets…", async () => {
      const payload = await resumePayload();
      return postJson("/api/enhance-bullets", { text: payload.resume_text || state.resumeMarkdown });
    });
  });
  document.getElementById("run-linkedin")?.addEventListener("click", () => {
    void runTool("linkedin", "Optimizing LinkedIn…", async () => {
      const payload = await resumePayload();
      return postJson("/api/linkedin", { text: payload.resume_text || state.resumeMarkdown });
    });
  });
  document.getElementById("run-chat")?.addEventListener("click", () => {
    void runTool("chat", "Asking the resume assistant…", async () => {
      const payload = await resumePayload();
      const question = (document.getElementById("chat-question") as HTMLTextAreaElement).value;
      return postJson("/api/chat", { resume_text: payload.resume_text || state.resumeMarkdown, question });
    });
  });
  document.getElementById("run-match")?.addEventListener("click", () => {
    void runTool("match", "Comparing jobs…", async () => {
      const payload = await resumePayload();
      const raw = (document.getElementById("tool-jds") as HTMLTextAreaElement).value;
      const job_descriptions = raw.split(/\n---\n/).map((item) => item.trim()).filter(Boolean);
      return postJson("/api/match", { resume_text: payload.resume_text || state.resumeMarkdown, job_descriptions });
    });
  });
  document.getElementById("run-gap")?.addEventListener("click", () => {
    void runTool("gap", "Checking skills gap…", async () => {
      const payload = await resumePayload();
      const jd = ((document.getElementById("tool-jds") as HTMLTextAreaElement).value.split(/\n---\n/)[0] || "").trim();
      return postJson("/api/skills-gap", { resume: payload.resume, resume_text: payload.resume_text, job_description: jd });
    });
  });
  document.getElementById("run-cover")?.addEventListener("click", () => {
    void runTool("cover", "Generating cover letter…", async () => {
      const payload = await resumePayload();
      const job_description = (document.getElementById("tool-jd") as HTMLTextAreaElement).value;
      return postJson("/api/cover-letter", { resume: payload.resume, resume_text: payload.resume_text, job_description });
    });
  });
  document.getElementById("run-interview")?.addEventListener("click", () => {
    void runTool("interview", "Generating interview questions…", async () => {
      const payload = await resumePayload();
      const job_description = (document.getElementById("tool-jd") as HTMLTextAreaElement).value;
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

async function boot(): Promise<void> {
  applyTheme(theme());
  window.addEventListener("popstate", render);
  render();
  await loadMeta();
}

void boot();
