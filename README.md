<div align="center">
  <img src="assets/logo.svg" width="86" alt="Zocalhost">
  <h1>Zocalhost</h1>
  <p><strong>Your localhost. Everywhere.</strong></p>
  <p>Expose your local HTTP server with a name you choose.</p>
  <p>
    <img src="assets/badge-beta.svg" alt="v0.1.1 beta">
    <img src="assets/badge-python.svg" alt="Python 3.9+">
    <a href="https://zocalho.st">Website ↗</a>
  </p>
  <img src="assets/terminal.svg" width="740" alt="Example Zocalhost terminal session">
</div>

## Get started

Install with one command:

```sh
curl -fsSL https://zocalho.st/cli | sh
```

The installer downloads a checksum-verified Python zipapp with its WebSocket dependency bundled and creates the `zocalhost` launcher. It does not require pip, venv or a compiler. No sudo or pipx is required. The POSIX-shell installer supports Linux, macOS, iSH, WSL and Windows Git Bash with Python 3.9+ installed. Bash works as well.

If the installer prints a PATH command, run it in your current terminal (new shells will pick up the updated path).

<details>
<summary>Manual install (optional)</summary>

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install .
zocalhost --version
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.

</details>

### Sign in

```sh
zocalhost login
```

Your normal browser opens Zentr's sign-in page. Sign in on that page, not in your terminal.
If you are using a terminal without a browser launcher, run `zocalhost login --no-browser` and open the printed URL on the same device. The callback uses localhost port 8765; the CLI must remain running.

### Share a local app

Start a local web server, then in another terminal:

```sh
zocalhost expose 3000 --subdomain myapp
```

The reserved address is `https://myapp.zocalho.st`. The tunnel stays connected until you stop the command with Ctrl-C. Only the specified local HTTP port is forwarded; not your computer or network as a whole.

```sh
zocalhost list       # your reserved names
zocalhost logout     # revoke the saved CLI session
```

## How it works

```text
  Visitor             Zocalhost              Your computer
  HTTPS  ──────────▶  Edge relay  ◀────────  CLI: localhost:3000
                      WebSocket              (outbound only)
```

There is no router setup, inbound port forwarding or app upload. The relay terminates HTTPS and forwards HTTP over an authenticated outbound WebSocket.

## Beta limitations

| Feature | Beta |
| --- | --- |
| Sign-in | Zentr OAuth + S256 PKCE; 24-hour CLI session |
| Reservations | Up to 3 names per account; initial 50-name capacity |
| Requests | HTTP only; 1 MiB request, 2 MiB response |
| Traffic | 60 requests/min and 600/day per tunnel; 8 concurrent |
| Connections | One live connection per name; up to 24 hours |
| Not supported yet | Raw TCP/UDP, forwarded WebSockets, streaming, custom domains, hosting |

The relay and wildcard HTTPS routing are deployed. The HTTP forwarding workflow passed local integration tests; a real-account sign-in test is still pending before general availability. The terminal screenshot is an illustrative example.

### Security

Exposing an app makes it reachable by others. Do not expose databases, administrative panels, files, or services containing private data unless the app itself has suitable access controls. The CLI never asks for your password and stores its scoped session in your private configuration directory. The beta is not an anonymity service and is not intended for abusive or illegal traffic.

See [SECURITY.md](SECURITY.md) for responsible reporting guidance.

## Development

```sh
python3 -m unittest -v
```

This repository contains the client only. The relay and deployment configuration are maintained separately.

<div align="center">
  <sub>Built for developers. <a href="https://zocalho.st">zocalho.st</a></sub>
</div>

