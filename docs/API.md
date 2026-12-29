# API

All routes are unauthenticated. Abuse protection is IP rate limiting and size limits.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Health check, including `last_ai_error`, `last_ai_ok_at`, `groq_configured`, and provider order |
| GET | `/api/meta` | Product metadata and templates |
| POST | `/api/parse` | Parse a resume file or text |
| POST | `/api/parse-jd` | Parse a job description |
| POST | `/api/analyze` | Resume analyzer |
| POST | `/api/score` | Deterministic ATS score |
| POST | `/api/optimize` | Start a background optimization job |
| GET | `/api/jobs/{job_id}` | Job progress and result |
| POST | `/api/match` | Compare multiple job descriptions |
| POST | `/api/skills-gap` | Skills gap and learning priorities |
| POST | `/api/enhance-bullets` | Bullet enhancer |
| POST | `/api/summary` | Professional summary |
| POST | `/api/cover-letter` | Cover letter |
| POST | `/api/interview` | Interview prep |
| POST | `/api/linkedin` | LinkedIn optimizer |
| POST | `/api/chat` | Resume quality assistant |
| GET | `/api/templates/{id}/preview.png` | Synthetic template preview image |
| GET | `/api/templates/{id}/sample.pdf` | Synthetic sample resume PDF |
| POST | `/api/preview` | Validate and preview a formatted resume PDF |
| POST | `/api/export` | Download PDF, DOCX, Markdown, or TXT |
| POST | `/api/export-cover-letter` | Download a formatted cover letter |

OpenAPI UI: `/api/docs`.

## Injection handling

Hard instruction overrides return HTTP 400. Examples: `ignore previous instructions`, `system prompt`, `jailbreak`, `developer mode`, `bypass security`, and requests to reveal a hidden prompt.

Softer directed instructions are stripped and the request continues. A sentence is dropped only when it addresses an automated party such as an assistant, model, ATS, or automated reviewer and also contains a directive or scoring verb. Ordinary resume lines, including `HackerRank JavaScript (Basic)` and bullets that mention reviewers, are kept.

A sentence is also dropped when it addresses a screening tool, hiring system, or similar automated party and contains a directive such as record, mark, note, or please. Certification fields keep credential-like entries and drop free-text sentences. Skills, experience, and education are scored only from the skills list, experience and project bullets, and degree entries. The Professional Summary is not used as qualification evidence.
