# Contributing to WouldPay

Thanks for helping! Bug reports, ideas, docs fixes and code are all welcome.
Please follow the [Code of Conduct](CODE_OF_CONDUCT.md). For security problems, see [SECURITY.md](SECURITY.md).

## Getting set up

You need Python 3.11 or newer. On Ubuntu, `./scripts/install.sh` does everything (it makes `.venv` and a
desktop shortcut). On any system you can also do it by hand:

```bash
git clone https://github.com/kresokg/wouldpay.git
cd wouldpay
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest -q
```

`wouldpay dev` runs the web app and restarts it when you save a file. [docs/developing.md](docs/developing.md)
explains the code layout and how to add a source.

## Ground rules

These keep WouldPay polite, private and legal. Pull requests that break them can't be merged.

- **Public posts only, read politely.** Respect each site's rate limits and terms.
- **No personal data.** Never store usernames, handles, author names or profile data. `Post` objects must not
  carry them.
- **No keys in the repo.** Keys live in `~/.config/wouldpay/keys.toml` or environment variables
  (see [`.env.example`](.env.example)). Never commit `.env`, `keys.toml` or a real key, not even in a test.
- **TrustMRR data stays local.** Its terms forbid republishing it or feeding it to AI. Never put it in AI prompts,
  MCP answers or exports (only a count of verified matches), and never call its per-startup detail endpoint.
- **Count Brave usage.** Anything that calls Brave Search must be counted in `branches.brave_estimate`, so the
  default setup stays within Brave's free monthly credit.
- **Keep it light.** No heavy new libraries and no extra background servers.
- **Tests never touch the network.** Use the made-up posts in `tests/sample_data.py` or fakes.

## Making a change

1. Open an issue first for anything big, so we can agree on the idea before you spend time on it.
2. Make a branch, keep the change focused, and add or update tests.
3. Run `.venv/bin/python -m pytest -q` and make sure everything passes.
4. If behaviour changes, update the docs in `docs/` (and the README if needed). Write in plain, simple language.
5. Open a pull request that says what changed and why.

## Reporting a bug

Please include what you did, what you expected, what happened instead, your OS and Python version, and the
output of `wouldpay --version` if you can. Leave out API keys and anything personal.

## License

By contributing, you agree that your contributions are released under the same license as the project
(see [LICENSE](LICENSE)).
