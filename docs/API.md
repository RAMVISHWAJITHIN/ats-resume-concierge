# API

All routes are unauthenticated. Abuse protection is IP rate limiting and size limits.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Health check |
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
| POST | `/api/export` | Download PDF, DOCX, Markdown, or TXT |

OpenAPI UI: `/api/docs`.
