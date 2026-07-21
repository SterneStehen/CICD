# Glass Agent

Glass Agent is a private, voice-first assistant for Even G2. It transcribes a short question, asks the locally authenticated Codex CLI for a concise answer, and renders the result in the glasses. It also exposes an authenticated DevOps command API for controlled host operations.

It is not a replacement for [Even Terminal](../even-terminal/README.md): use Even Terminal for long coding sessions, approvals, or editing. Glass Agent is for short voice questions and read-mostly operational checks.

## Features

- `POST /v1/chat/completions` and `POST /`: OpenAI-compatible, Codex-backed short answers.
- `GET /health`: health check.
- `POST /command`: allow-listed host, Docker, Kubernetes, Git, and Terraform actions.
- `POST /ask`: short answers from a local Ollama instance.
- `WS /g2/ws`: PCM audio from a G2 app to STT and Codex.

Mutating command actions require a second request with a short-lived confirmation token. `AGENT_MODE=safe` is the default.

## Security first

Glass Agent can access Codex and selected host tools. Keep it on a private LAN or Tailscale network. Do not put it behind an unauthenticated public reverse proxy.

Generate an API token before starting:

```bash
openssl rand -hex 32
```

Copy `.env.example` to `.env` and set that value as `GLASS_AGENT_TOKEN`. The process refuses missing, placeholder, or short tokens. See [SECURITY.md](SECURITY.md) before deployment.

The G2 WebSocket supports `?token=...` because some clients cannot attach an Authorization header. Treat pairing URLs and QR codes as secrets: they can appear in browser history and logs. Use a unique token and rotate it if one is shared.

## Local development

Requirements: Python 3.11+, a working authenticated `codex` CLI, and optional Ollama/faster-whisper support.

```bash
cp .env.example .env
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[test,voice]"
uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Run checks:

```bash
pytest
cd addCodexAi && npm ci && npm run build
```

## G2 client

`addCodexAi/` is the Even Hub client. It intentionally contains no real server address or token.

1. In `addCodexAi/app.json`, replace `example.invalid` with your private `wss://` host and rebuild the package.
2. Start the Vite app with `npm run dev` or build with `npm run pack`.
3. Create a private QR URL that sets the WebSocket endpoint. Do not commit the QR image or URL.

## Docker

The Compose file is deliberately read-only by default and binds only to loopback. It requires explicit local paths for your Codex credentials and binary:

```bash
cp .env.example .env
export CODEX_CONFIG_DIR=/absolute/path/to/codex-home
export CODEX_BINARY_HOST=/absolute/path/to/codex
docker compose up --build
```

The default container has no Docker socket or kubeconfig. Add those mounts only in a private deployment where the related `/command` capabilities are required.

## Kubernetes

`deploy/k8s/` is the Kubernetes equivalent of the Compose deployment. It keeps
the application filesystem read-only, provides an in-memory `/tmp`, disables
the service-account token, and exposes only a `ClusterIP` Service (no Ingress).

Build and make the image available to the cluster, then prepare the two private
inputs. `storage.example.yaml` uses `hostPath` only as a single-node example;
replace it with storage appropriate for your cluster. The Codex-binary volume
must contain an executable file named `codex`.

```bash
cd deploy/k8s
cp secret.example.yaml secret.yaml
# Edit secret.yaml and set a real GLASS_AGENT_TOKEN.
# Edit storage.example.yaml and replace every /absolute/path/to/... value.
kubectl apply -f storage.example.yaml
kubectl apply -f secret.yaml
kubectl apply -k .
```

For a local image, load it into the cluster first (for example with `kind load
docker-image glass-agent:latest`). To reach the private service locally:

```bash
kubectl port-forward service/glass-agent 8080:8080
```

The default deployment has no Docker socket or kubeconfig. Add those only in a
private deployment after reviewing the `/command` permissions.

## Project layout

```text
app/             FastAPI, Codex bridge, STT, and command policy
addCodexAi/      Even Hub voice client
deploy/k8s/      private-deployment templates
tests/           backend tests
```

## License

MIT. See [LICENSE](LICENSE).
