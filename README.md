# 🧭 selenium-webkitgtk

> A WebKit browser image for Selenium Dynamic Grid: the engine behind Safari, in a Linux container.

- ✅ Works with an unmodified `selenium/node-docker`: one container per session
- ✅ File upload and download work through Selenium Grid
- ✅ Multi-architecture: `linux/amd64` and `linux/arm64`, no emulation on Apple Silicon
- ✅ Renovate proposes every new WebKitGTK version, and the contract test checks it before it is published

[![Build](https://img.shields.io/github/actions/workflow/status/quokkify/selenium-webkitgtk/build.yml?branch=main&label=build)](https://github.com/quokkify/selenium-webkitgtk/actions/workflows/build.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

---

## ⚡ Quick start

Add the image to the `[docker]` section of the `selenium/node-docker` configuration, next to the browsers you already have:

```toml
[docker]
configs = [
  "ghcr.io/quokkify/selenium-webkitgtk:stable", "{\"browserName\": \"safari\", \"se:downloadsEnabled\": true}"
]
```

Then ask the grid for `safari`. With Selenide:

```java
Configuration.remote = "http://localhost:4444/wd/hub";
Configuration.browser = "safari";
```

`se:downloadsEnabled` belongs in the stereotype because Selenium Grid adds it only for the browsers it knows. Without
it, a session that asks for downloads matches no slot and waits in the queue.

---

## 📦 What is inside

| Component      | Details                                                                                 |
| -------------- | --------------------------------------------------------------------------------------- |
| Base           | Debian `trixie-slim`, pinned by digest                                                  |
| Browser        | WebKitGTK MiniBrowser and `WebKitWebDriver` from Debian, pinned and updated by Renovate |
| Display        | Xvfb, 1920x1080 by default                                                              |
| Fonts          | DejaVu, Liberation                                                                      |
| [`adapter.py`] | Translates between Selenium Grid and the driver, Python standard library only           |

To see the WebKitGTK version of an image:

```sh
docker run --rm --entrypoint dpkg-query ghcr.io/quokkify/selenium-webkitgtk:stable -W webkitgtk-webdriver
```

[`adapter.py`]: rootfs/opt/webkitgtk/adapter.py

### Why an adapter

`WebKitWebDriver` does not know the Selenium Grid extensions:

| Request                   | What the adapter does                                                                 |
| ------------------------- | ------------------------------------------------------------------------------------- |
| `/wd/hub/*`               | Strips the prefix that Dynamic Grid always adds                                       |
| New session               | Drops `browserName`, because the driver only accepts `MiniBrowser`                    |
| `/se/file`                | Stores the uploaded file next to the browser                                          |
| `/se/files`               | Lists, returns and deletes downloads; unfinished ones are not listed                  |
| Cookie without `sameSite` | Sets `Lax`: the driver reports success but silently drops a cookie without this field |

---

## 📜 Image contract

[`tests/contract.py`](tests/contract.py) checks these properties on both architectures before anything is published.

1. WebDriver listens on port `4444`, with and without the `/wd/hub` prefix. `GET /status` answers 200 once a session can start.
2. A container serves one session at a time.
3. Every failed `GET`, `POST` or `DELETE` request gets a WebDriver error, never a dropped connection.
4. The container stops at once on `SIGTERM` with exit code 0, and exits with code 1 when any of its processes dies.
5. It runs as uid `1200`, without root.

| Variable           | Default | Effect        |
| ------------------ | ------- | ------------- |
| `SE_SCREEN_WIDTH`  | `1920`  | Screen width  |
| `SE_SCREEN_HEIGHT` | `1080`  | Screen height |

---

## 🚧 Limits

- It is not Safari: network stack, media codecs, fonts and form controls differ. Check critical flows in real Safari.
- The user agent says Linux, and the session reports `MiniBrowser` as the browser name.
- There is no CDP, no VNC and no video recording.
- The first screenshot of a session can be blank, because it may be taken before the page is painted.
- A download that the server cuts off is returned as a truncated file, without an error.
- A grid that also has a real Safari node needs another way to tell them apart, because both use `safari`.

---

## 🏷️ Tags

| Tag            | Property                                          | Used for                 |
| -------------- | ------------------------------------------------- | ------------------------ |
| `:stable`      | Moving, always the latest tested image            | Consumers, with a digest |
| `:YYYYMMDD-rN` | Immutable, one per real change (`N` = run number) | Rollback                 |

Pin the digest, so that every run uses the same browser: `ghcr.io/quokkify/selenium-webkitgtk:stable@sha256:...`.
Renovate keeps such a reference up to date. There is no `latest`.

---

## 💻 Local development

```sh
docker build -t selenium-webkitgtk:dev .
python3 -I tests/contract.py selenium-webkitgtk:dev
sh ci/size-budget.sh selenium-webkitgtk:dev 800
sh tests/composition.sh selenium-webkitgtk:dev
sh tests/ci-publish.sh
sh tests/public-boundary.sh
```

---

## 🔍 Project documentation

- [Build and release](docs/build.md)
- [Security policy](SECURITY.md)
- [ci-kit onboarding](docs/ci-kit.md), the repository tooling from [`quokkify/ci-kit`](https://github.com/quokkify/ci-kit)

---

## 📄 License

selenium-webkitgtk is available under the [MIT License](LICENSE).
