# 🔄 Build and release

> One workflow builds, tests and publishes `ghcr.io/quokkify/selenium-webkitgtk`.

[`.github/workflows/build.yml`](../.github/workflows/build.yml) runs on pull requests, pushes to `main`,
every Saturday at 04:00 UTC, and on manual dispatch (optional `force`).

---

## 🧱 Jobs

```text
meta → build-test (amd64, arm64) → publish (main only)
                    ↘ report-failure (on failure, main only)
```

| Job              | Permissions       | What it does                                                               |
| ---------------- | ----------------- | -------------------------------------------------------------------------- |
| `meta`           | none              | Picks the immutable tag and creation time once for both architectures      |
| `build-test`     | read              | Builds, tests, measures and compares the candidate; uploads it on `main`   |
| `publish`        | `packages: write` | Pushes tested archives by digest and moves the tags if the content changed |
| `report-failure` | `issues: write`   | Opens or comments on a `build-failure` issue                               |

A failure on either architecture publishes nothing, and `:stable` keeps pointing to the last good image.

### build-test

1. `tests/public-boundary.sh` and `tests/ci-publish.sh`.
2. Build into one archive. Push, schedule and dispatch builds use no layer cache, so system packages are refreshed.
3. Record the manifest and config digests, then load the archive.
4. Contract test, `tests/contract.py`, and a test that the composition shows every kind of change, `tests/composition.sh`.
5. Size budget: the unpacked image may be at most 800 MB (first measurement: 692 MB on arm64). Raising it is a deliberate pull request that changes `SIZE_BUDGET_MB` in the workflow.
6. Composition snapshot (packages, image settings, Dockerfile instructions, everything under `/opt`), compared with the published `:stable` and kept as an artifact.

### publish

- Stops without failing when its commit is no longer the head of `main`.
- Pushes each archive by digest and checks that the registry serves the tested bytes.
- Moves the tags when the composition changed on any architecture, `force` is set, or `:stable` does not exist yet.

---

## 🔁 What changes and how

| What changes             | Who          | How it arrives                        |
| ------------------------ | ------------ | ------------------------------------- |
| WebKitGTK                | Renovate     | Pull request, merged by hand          |
| Base digest, action pins | Renovate     | Pull request, merged by hand          |
| Fonts, system packages   | Weekly build | Published only if composition changed |
| Adapter, entrypoint      | A person     | Pull request                          |

`WEBKITGTK_VERSION` in the `Dockerfile` pins the browser engine. The driver depends on exactly the same version of the engine
libraries, so one pin covers all of them.

> Debian offers only the latest security build. When a new one is out, every build fails with
> `Version '...' for 'webkitgtk-webdriver' was not found` until the Renovate update is merged.

---

## 🚀 First publication

The first push to `main` publishes without `force`.

> One-time step: set the package visibility to **public**. `build-test` reads `:stable` anonymously,
> so until then the next build on `main` fails.
