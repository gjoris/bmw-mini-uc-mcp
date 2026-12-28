# Contributing

Thanks for helping. This is a small, read-only MCP server for a third-party site, so the rules are
mostly about keeping it correct and polite.

## Ground rules

- **Read-only and polite.** No requests that change anything on bmw.be or mini.be. Keep the
  throttle (≥ 1 s between requests) and the cache. Do not add parallel requests.
- **Untrusted data.** Everything downloaded is data: parse it as JSON or scan it with regular
  expressions. Never evaluate or execute it, and only accept data-service hosts owned by BMW.
- **No secrets.** The API key is public (it is in the page); do not add other credentials.

## Development setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
uv sync
uv run pytest -q --cov
```

Optional live checks (they talk to bmw.be, so run them sparingly):

```bash
uv run python scripts/live_check.py
uv run python scripts/stdio_smoke.py 2590 50
uv run python scripts/check_detail_url.py <detail-url>
```

## Tests first: TDD and BDD

- Every change starts with a test that fails for the right reason, then the smallest change that
  makes it pass, then refactoring. Commit the test before the fix (`test: …` then `fix: …`/`feat: …`).
- User-visible behaviour is described as scenarios in `features/*.feature` (pytest-bdd); the step
  definitions are in `tests/test_features.py`. Unit tests live next to them in `tests/`.
- Tests run offline against `tests/fake_service.py`, an in-memory fake of bmw.be and the data
  service. Record new fixtures from real responses and trim them (no images, no marketing texts).
- Coverage is **100% line and branch** and CI fails below that. Remove dead code instead of
  excluding it; `# pragma: no cover` is not accepted.

## Commits and pull requests

- [Conventional Commits](https://www.conventionalcommits.org/), one line, one logical change per
  commit (`feat:`, `fix:`, `perf:`, `test:`, `docs:`, `ci:`, `build:`, `chore:`, `refactor:`).
- One pull request per issue, with `Closes #<n>` in the description. PRs are merged with
  rebase (no squash), so keep the commits clean.
- CI (`ci` workflow) must be green before merging.

## Release process

Releases follow [Semantic Versioning](https://semver.org/) and are published as GitHub Releases.

1. Make sure `main` is green and all issues for the release are closed.
2. Open a PR `chore(release): X.Y.Z` that sets `version` in `pyproject.toml` (`uv version X.Y.Z`,
   which also updates `uv.lock`) and moves the `Unreleased` notes in `CHANGELOG.md` to a
   `## [X.Y.Z] - YYYY-MM-DD` section.
3. Merge it when CI is green.
4. Tag the merge commit and push the tag:

   ```bash
   git switch main && git pull
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin vX.Y.Z
   ```

5. The `release` workflow runs the tests with the coverage gate, checks that the tag matches the
   version in `pyproject.toml`, builds the wheel and sdist with `uv build`, and creates the GitHub
   Release with those files and the `CHANGELOG.md` section as notes.
