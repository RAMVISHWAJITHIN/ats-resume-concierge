# Architecture

ATS Resume Concierge keeps the original Google ADK multi-agent playground and adds a public web pipeline.

## Original ADK path

- `app/agent.py`: root orchestrator, resume tailor agent, ATS evaluator agent
- `app/mcp_server.py`: FastMCP tools
- `app/security/checkpoint.py`: injection and PII checkpoint
- `make playground`: ADK web UI

## Public web path

1. FastAPI receives an upload or pasted text
2. Security checkpoint and upload validation
3. Parser builds a structured resume
4. Job description analyzer extracts stated and inferred requirements
5. Deterministic ATS scorer computes a baseline
6. Tailor rewrites wording using source evidence
7. Claim validator blocks unsupported facts
8. Structured resume JSON is validated, then a deterministic template renderer produces PDF and DOCX from one layout plan
9. Document quality is checked before preview and download
10. The tailored resume is scored again

Gemini is used only when `GOOGLE_API_KEY` is set. The LLM never invents the ATS score.

## Why ADK was preserved

The ADK agents and MCP server remain useful for playground and Agent Runtime deployments. The public site uses a deterministic orchestrator so scoring, validation, and file generation stay testable without a model.
