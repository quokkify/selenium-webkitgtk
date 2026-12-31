# 🔐 Security policy

> The image runs a test browser. It is meant for a private Selenium Grid, not for a public network:
> WebDriver has no authentication, so anyone who reaches port 4444 controls the browser.

## ✅ Supported versions

| Tag            | Fixes                                |
| -------------- | ------------------------------------ |
| `:stable`      | yes                                  |
| `:YYYYMMDD-rN` | no; kept for rollback, never rebuilt |

## 🚨 Reporting a vulnerability

Use GitHub's private vulnerability reporting for this repository. Do not open a public issue
with exploit details or credentials.

Include the image tag or digest, reproduction steps, and the impact.

## 🚧 Public content boundary

This repository is public. Never commit credentials, internal addresses, home directory paths or personal names.
CI enforces part of this with `tests/public-boundary.sh` and gitleaks; the rest is the reviewer's job.
