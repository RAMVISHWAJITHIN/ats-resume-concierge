# ATS Resume Concierge

**Your next opportunity starts with a better resume.**

Making professional, AI-powered resume assistance accessible to everyone.

ATS Resume Concierge is a free, open-source resume optimization platform. There is no registration, no subscription, and no paywall. Open the site, upload a resume, paste a job description, and review an honest tailored result.

## What it does

- Parse PDF, DOCX, and TXT resumes into a structured profile
- Analyze a job description for stated and inferred requirements
- Tailor wording without fabricating skills, employers, or metrics
- Score the resume with a deterministic ATS engine and explain the result
- Download PDF, DOCX, Markdown, or TXT
- Extra tools: resume analyzer, job match, skills gap, cover letter, interview prep, LinkedIn optimizer, and a resume-grounded assistant

ATS scores are estimates. A 90+ result is only realistic when the resume already evidences the role's real requirements.

## Privacy

- No accounts
- Resumes are not stored permanently by default
- Optional history stays in your browser and can be deleted
- If Gemini is configured, document text is sent to Google Gemini for processing
- API keys stay on the server

## Quick start

Prerequisites: Python 3.11+, [uv](https://docs.astral.sh/uv/), Node.js 22+.

```bash
git clone https://github.com/RAMVISHWAJITHIN/ats-resume-concierge.git
cd ats-resume-concierge
cp .env.example .env   # add GOOGLE_API_KEY if you want Gemini tailoring
make install
make frontend
make run
```

Open http://localhost:8000

Without `GOOGLE_API_KEY`, parsing, scoring, document generation, and evidence-preserving wording improvements still work. Gemini-backed rewriting is skipped rather than faked.

### ADK playground (original agent UI)

```bash
make playground
```

Opens the Google ADK playground at http://localhost:18081

## Configuration

See `.env.example` and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

| Variable | Purpose |
| --- | --- |
| `GOOGLE_API_KEY` | Server-side Gemini key from [Google AI Studio](https://aistudio.google.com/apikey) |
| `GEMINI_MODEL` | Gemini model id, default `gemini-3.5-flash-lite` |
| `GEMINI_FALLBACK_MODEL` | Second Gemini model used if the primary model fails; default `gemini-flash-lite-latest` |
| `GROQ_API_KEY` | Optional server-side Groq key used only after every Gemini model fails. Users are never asked for this key. |
| `GROQ_MODEL` | Groq model id, default `openai/gpt-oss-20b` |
| `CORS_ORIGINS` | Allowed browser origins |
| `RATE_LIMIT_PER_MINUTE` | Per-IP request limit |

## Architecture

The original ADK agents, MCP tools, and security checkpoint remain. The public site adds a FastAPI pipeline:

Security checkpoint → parse → JD analysis → baseline score → tailor → claim validation → generate → re-score

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/API.md](docs/API.md)

## Tests

```bash
make test
make lint
make typecheck
```

Live Gemini tests run only when `GOOGLE_API_KEY` is set.

## Deployment

A container host is the recommended production target. Render steps are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), and [SECURITY.md](SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).

Some Google ADK scaffold files in `app/agent_runtime_app.py`, `app/app_utils/`, and `deployment/` retain their original Apache-2.0 notices.
