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
- `GEMINI_MODEL`: default `gemini-3.5-flash-lite` (override if needed)
- `GEMINI_FALLBACK_MODEL`: second Gemini model used when the primary model fails; default `gemini-flash-lite-latest`
- `GROQ_API_KEY`: optional server-side Groq key. Leave unset to keep Gemini-only behavior. Users are never asked for this key.
- `GROQ_MODEL`: optional Groq model id, default `openai/gpt-oss-20b`

No database, Redis, or object storage is required.

Fallback order is Gemini primary, Gemini fallback, optional Groq, then evidence-preserving deterministic rewriting. If every AI provider fails, the app shows a clear banner with a Retry with AI button. It does not invent resume content.

## Docker

```bash
docker build -t ats-resume-concierge .
docker run --rm -p 8000:8000 -e PORT=8000 -e GOOGLE_API_KEY=... -e ENVIRONMENT=production ats-resume-concierge
```

The container listens on `$PORT` (Render sets this automatically) and serves both `/api/health` and the built frontend.

## Render (click by click)

1. Push this repository to GitHub, including `render.yaml` and `Dockerfile`.
2. Open [https://dashboard.render.com](https://dashboard.render.com) and sign in.
3. Click **New** → **Blueprint**.
4. Connect the GitHub account that can read `RAMVISHWAJITHIN/ats-resume-concierge` if asked.
5. Select the `ats-resume-concierge` repository.
6. Confirm the Blueprint file is `render.yaml`.
7. When Render asks for `GOOGLE_API_KEY`, paste the Gemini API key from Google AI Studio. Do not put the key in git.
8. Leave `GEMINI_MODEL` as `gemini-3.5-flash-lite` unless you intentionally want another model. `GROQ_API_KEY` is optional and server-side only.
9. Click **Apply** / **Create** to start the first deploy.
10. Wait until the service status is **Live**. The health check path is `/api/health`.
11. Open the service URL. It looks like `https://ats-resume-concierge.onrender.com` (Render may add a suffix if that name is taken).
12. If the live URL is not exactly `https://ats-resume-concierge.onrender.com`, open the service **Environment** page and set `CORS_ORIGINS` to the exact `https://…onrender.com` URL, then save. The app also allows `RENDER_EXTERNAL_URL` and `*.onrender.com` automatically.
13. Visit `/api/health` and confirm `"status":"ok"`. Then open the site root and run one resume optimization.

Free Render services sleep after idle time. The first request after sleep can take about a minute.

## Health and rollback

- Health: `GET /api/health`
- Roll back by redeploying the previous image tag, or in Render use **Manual Deploy** → **Deploy previous commit**
- Jobs are in-memory; a restart drops in-flight jobs, which is acceptable because resumes are not stored

## Logging

Logs include event names, timings, model ids, and character counts. They must not include resume contents, job description contents, or API keys.
