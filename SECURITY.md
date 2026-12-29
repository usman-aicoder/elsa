# Security

## How Elsa is meant to run

Elsa runs at home on your own machine and has **no login**. Anyone who can reach its port
(8000) can read and change your data. So:

- Keep Elsa on your home network only. **Don't forward port 8000 on your router** and don't put
  it behind a public reverse proxy.
- To use Elsa away from home, use the Telegram bot (it only answers chats paired with a
  one-time code), or
  a private network such as [Tailscale](https://tailscale.com) or WireGuard.
- API keys and tokens (Telegram, Google, Anthropic or OpenAI, Perplexity) are stored in
  `<data>/secrets.json` with permission 600. They are never written to the logs, and the API
  never sends them back.
- Nothing is sent to a cloud model unless you turn on that switch in Settings. Email content
  is never kept in the training examples.

## Reporting a vulnerability

Please **don't open a public issue** for a security problem. Use GitHub's
[private vulnerability reporting](https://github.com/usman-aicoder/elsa/security/advisories/new)
and include the steps to reproduce it. You'll get an answer within a week.
