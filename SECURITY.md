# Security

## Reporting a problem

Please do not open a public issue for a security problem. Use GitHub's private reporting instead:
**Security → Report a vulnerability** on this repository. You will get an answer as soon as possible.

Useful things to include: what you found, how to reproduce it, and which version or commit you used.

## Keys and personal data

- WouldPay ships with no API keys. Your keys stay in `~/.config/wouldpay/keys.toml` (readable only by you) or
  in environment variables (see [`.env.example`](.env.example)). Never paste a key into an issue or pull request.
- If you think you committed a key by mistake, revoke it with the service first, then tell us.
- WouldPay never stores usernames, handles or author names. See
  [Privacy, safety and data rules](docs/privacy-and-safety.md).
