<p align="center">
  <img src="assets/banner-claude.svg" alt="Working notes: how Claude works in index-store-reader." width="100%">
</p>

## Toolchain

- Python 3.10 or newer, standard library only: `src/index_store_reader.py` is the whole library.
- A Swift toolchain for `libIndexStore` and the tests (Xcode on macOS, swift.org on Linux).
- Lines at most 100 characters (`.editorconfig`).

## Commands

- All checks, as CI runs them: `check-pipeline` (check-pipeline.toml)
- Tests: `PYTHONPATH=src python3 -m unittest discover -s Tests` (builds a tiny Swift package first)

## Hard rules

- No dependency beyond the Python standard library.
- The numbers in `Role`, `Kind` and `Accessor` come from `indexstore.h`; never invent one.
- Every C function goes into `FUNCTIONS` with its argument and result types before it is called.

## Where things go

- Library: `src/index_store_reader.py`
- Tests: `Tests/test_index_store_reader.py`

## Before every commit

Run the tests; add a line to `CHANGELOG.md` under a new version for anything a user notices.

## Git

- English everywhere; commit messages follow Conventional Commits (`feat:`, `fix:`, `docs:` …).
- Work on a branch and merge into `main` through a pull request with green CI.
- A release is a tag `vX.Y.Z` that matches `pyproject.toml` and `CHANGELOG.md`.

<p align="center">
  <img src="assets/banner-claude-footer.svg" alt="index-store-reader, built with Claude Code" width="480">
</p>
