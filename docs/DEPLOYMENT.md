# Deployment

## Recommended shape

- One container running FastAPI + the built frontend
- HTTPS terminated by the host (Render, Fly.io, Cloud Run, or similar)
- `GOOGLE_API_KEY` stored as a host secret
- Frontend served from the same origin so the browser never needs a backend URL with secrets

Vercel can host a static frontend, but the Python ADK/FastAPI backend needs a long-running container because optimization jobs can exceed typical serverless timeouts. If you split hosts, set `CORS_ORIGINS` to the frontend origin and point the frontend at the API. The default build uses same-origin `/api` requests.

## Environment

Copy `.env.example`. Required for AI tailoring:

- `GOOGLE_API_KEY`: Gemini API key from https://aistudio.google.com/apikey
- `GEMINI_MODEL`: default `gemini-2.5-flash`

No database, Redis, or object storage is required.

## Docker

```bash
docker build -t ats-resume-concierge .
docker run --rm -p 8000:8000 -e GOOGLE_API_KEY=... -e ENVIRONMENT=production ats-resume-concierge
```

## Health and rollback

- Health: `GET /api/health`
- Roll back by redeploying the previous image tag
- Jobs are in-memory; a restart drops in-flight jobs, which is acceptable because resumes are not stored

## Logging

Logs include event names, timings, and character counts. They must not include resume or job description contents.
