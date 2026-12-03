# Security Policy

## Supported Versions

Only the latest `main` branch is supported with security fixes.

## Reporting a Vulnerability

Please **do not** open a public issue for security problems.

Use GitHub's private vulnerability reporting:
<https://github.com/mohamed-amine-ben-mallessa/scrapling-kaggle-media-studio/security/advisories/new>

Include:
- A description of the issue and its impact.
- Reproduction steps or a proof of concept.
- The affected module and commit hash.

You can expect an initial response within 72 hours.

## Secret Handling

- `KAGGLE_API_TOKEN` must only live in `.env` (git-ignored, `chmod 600`) or in CI secrets.
- Never commit `~/.kaggle/kaggle.json`, `.netrc`, browser profiles or Datasets containing personal data.
- The CI workflow fails if a `KGAT_` token pattern is found in tracked files.

## Scope

This project performs web collection and media analysis on **public** content. Reports about platform terms-of-service violations, piracy or unauthorized redistribution are out of scope for security handling — see the License & Responsible Use section of the README.