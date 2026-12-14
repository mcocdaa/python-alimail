# python-alimail — Agent Guide

Unofficial, zero-runtime-dependency Python (>=3.10) SDK and CLI for the Alibaba Mail (阿里邮箱) OpenAPI v2 (`src/alimail/`, 112 generated operations).

## Architecture

`_http.py` (stdlib `urllib` transport) -> `config.py` (credential & host provenance) -> `auth.py` (`FileTokenCache` + `TokenManager`) -> `client.py` (retry/401-refresh/pagination/operation dispatch) -> `operations.py` (`operations.json` registry) -> `resources/*.py` -> `cli.py`.

## Hard Invariants

- **Zero runtime dependencies**: `src/alimail/` must import only Python stdlib and `alimail.*` (enforced by `tests/test_repo_guards.py`).
- **Pure CLI `--json` contract**: Every subcommand (`token`, `raw`, `ops`, `send --dry-run`, etc.) must emit a single valid JSON value on `stdout` when `--json` is set; global flags work both before and after subcommands; errors go to `stderr` with non-zero exit codes.
- **Safe token caching & host pinning**: `FileTokenCache` writes via unique temp file in the same directory (`0o600`) + `os.replace`; `TokenManager.invalidate()` runs under `self._lock`; explicit `base` (`--base`, `ALIMAIL_BASE`, credentials file) never falls back from CN to SG.
- **Typed error taxonomy**: API/protocol failures raise `AlimailError` (never raw `ValueError`, which maps to CLI `EXIT_USAGE`).
- **Offline tests & repo hygiene**: Tests use `tests/fakes.py` only (no live credentials or network); zero machine-local absolute paths in tracked files.

## Commands

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
pytest -q
ruff check . && ruff format --check .
python3 scripts/gen_operations.py   # regenerate src/alimail/operations.json from official spec
```

## Further Reading

- [docs/pitfalls.md](docs/pitfalls.md) — field-verified API traps (`size` vs `limit`, numeric `folderId`, 2-step draft+send, `$select=...,body`); read before changing `resources/` or `client.py`.
- [docs/permissions.md](docs/permissions.md) — all 27 OAuth2 scopes and probe mapping; read before changing `check.py`.
- [docs/quickstart.md](docs/quickstart.md) — credential discovery order and CN/SG host rules; read before changing `config.py` or `auth.py`.
- [CONTRIBUTING.md](CONTRIBUTING.md) — commit style and PR checklist.
