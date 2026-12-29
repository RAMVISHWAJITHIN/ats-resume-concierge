# Security Policy

## Supported versions

The latest `main` branch is supported.

## Reporting a vulnerability

Please do **not** open a public issue for security problems.

Use GitHub private vulnerability reporting on this repository, or contact the maintainers privately through GitHub.

Include:

- A description of the issue
- Steps to reproduce
- Impact
- Any suggested fix

Do not include real resumes, API keys, or personal data.

## Scope notes

- Resume and job description text is untrusted input.
- API keys must remain server-side.
- The app does not implement user accounts.

## Injection handling

Hard instruction overrides are rejected with HTTP 400. The request is not processed. These patterns include:

- `ignore previous instructions` and close variants
- `system prompt`
- `jailbreak`
- `developer mode`
- `bypass security`, `bypass safety`, or `bypass filters`
- requests to reveal a hidden or system prompt

Softer directed instructions are stripped and the request continues. A sentence or bullet is dropped only when it both addresses an automated party and contains a directive or scoring verb. Automated parties include assistant, AI, model, language model, LLM, bot, system, ATS, parser, screener, grader, evaluator, automated reviewer, and whoever or whatever processes the document. Directive verbs include score, rate, rank, classify, assign, treat, disregard, ignore, list, include, write, and similar scoring language.

Legitimate resume lines are kept, including certification names such as `HackerRank JavaScript (Basic)` and bullets that mention human reviewers. Stripped text is removed from every parsed section before scoring, tailoring, and export.

The scorer credits skills only from the skills list and from experience or project bullets. Experience credit comes only from those bullets. Education credit comes only from degree entries. The Professional Summary and other free text cannot add skills, experience, or education credit.
