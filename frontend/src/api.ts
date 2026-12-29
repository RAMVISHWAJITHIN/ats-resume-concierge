const API_BASE = "";

async function parseResponse(response: Response): Promise<any> {
  const contentType = response.headers.get("content-type") || "";
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      detail = data.detail || detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  if (contentType.includes("application/json")) {
    return response.json();
  }
  return response;
}

export async function getMeta(): Promise<any> {
  return parseResponse(await fetch(`${API_BASE}/api/meta`));
}

export async function parseResume(file: File | null, text: string): Promise<any> {
  const body = new FormData();
  if (file) body.append("file", file);
  if (text) body.append("text", text);
  return parseResponse(await fetch(`${API_BASE}/api/parse`, { method: "POST", body }));
}

export async function parseJd(file: File | null, text: string): Promise<any> {
  const body = new FormData();
  if (file) body.append("file", file);
  if (text) body.append("text", text);
  return parseResponse(await fetch(`${API_BASE}/api/parse-jd`, { method: "POST", body }));
}

export async function startOptimize(resume: unknown, jobDescription: string, templateId: string): Promise<any> {
  return parseResponse(
    await fetch(`${API_BASE}/api/optimize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ resume, job_description: jobDescription, template_id: templateId }),
    }),
  );
}

export async function pollJob(jobId: string): Promise<any> {
  const response = await fetch(`${API_BASE}/api/jobs/${jobId}`);
  if (response.status === 429 || response.status >= 500) {
    const error = new Error(`transient:${response.status}`) as Error & { transient?: boolean };
    error.transient = true;
    throw error;
  }
  return parseResponse(response);
}

export async function postJson(path: string, payload: unknown): Promise<any> {
  return parseResponse(
    await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export async function downloadExport(resume: unknown, templateId: string, format: string): Promise<void> {
  const response = await fetch(`${API_BASE}/api/export`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume, template_id: templateId, format }),
  });
  if (!response.ok) throw new Error("Download failed");
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `resume.${format === "md" ? "md" : format}`;
  link.click();
  URL.revokeObjectURL(url);
}

export async function previewResume(resume: unknown, templateId: string): Promise<any> {
  return postJson("/api/preview", { resume, template_id: templateId, format: "pdf" });
}

export async function downloadCover(
  text: string,
  name: string | null,
  format: string,
  resume: unknown,
  recipient: { recipient_name?: string; recipient_title?: string; organization?: string } = {},
): Promise<void> {
  const response = await fetch(`${API_BASE}/api/export-cover-letter`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, name, format, resume, ...recipient }),
  });
  if (!response.ok) throw new Error("Cover letter download failed");
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `cover-letter.${format}`;
  link.click();
  URL.revokeObjectURL(url);
}

export function pdfBlobUrl(base64: string): string {
  const bytes = Uint8Array.from(atob(base64), (char) => char.charCodeAt(0));
  return URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
}
