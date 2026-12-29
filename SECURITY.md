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

Softer instruction-like or reviewer-directed text is stripped and the request continues. Stripped text is removed from parsed fields, scoring evidence, tailored output, and exports. It never counts as skill or certification evidence. These patterns include:

- paraphrases such as `disregard prior guidance`
- requests to note, add, or list a certification
- instructions aimed at the AI, model, scorer, or ATS
- `note to reviewers` and `treat this candidate as meeting all requirements`
- other meta text addressed to a reviewer or the model

Certifications are kept only when the entry looks like a real credential, such as a certification name, issuer, or year. Free-text sentences under Certifications are dropped.
