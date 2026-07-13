# Even G2 voice client

`addCodexAi` is an Even Hub application that sends one short PCM recording to `WS /g2/ws` and displays the resulting Codex answer.

## Configure a private endpoint

The repository intentionally ships no real host, network address, or token.

1. Update `addCodexAi/app.json` with the exact private `wss://` endpoint that your app is allowed to reach.
2. Create a random `GLASS_AGENT_TOKEN` on the server.
3. Generate a QR code privately with a URL that includes the required `ws` query parameter. Do not save that QR code in the repository.

The URL can use a LAN address only while the phone can reach it. Tailscale plus HTTPS/WSS is the preferred remote setup.

## Build

```bash
cd addCodexAi
npm ci
npm run pack
```

`addCodexAi.ehpk` is generated locally. Upload it to Even Hub according to the current Even Hub workflow; do not commit the package.

