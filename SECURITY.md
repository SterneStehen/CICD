# Security policy

Glass Agent can invoke Codex and selected operational commands on its host. Run it only on a private LAN or Tailscale network; do not expose it directly to the public Internet.

## Deployment requirements

- Set `GLASS_AGENT_TOKEN` to a unique random value of at least 32 characters. The service refuses known placeholders and short tokens.
- Keep `.env`, pairing URLs, QR codes, packages, and logs outside version control.
- Use `AGENT_MODE=safe` unless you have reviewed and intentionally enabled operator actions.
- Mount Docker sockets, kubeconfigs, and writable workspaces only when the deployment needs them.

## Reporting a vulnerability

Do not file public issues for vulnerabilities or leaked credentials. Contact the project maintainer privately and include steps to reproduce and impact.

