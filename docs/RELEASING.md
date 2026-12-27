# Releasing

1. Update `__version__` in `src/figranium/__init__.py`, the version in `pyproject.toml`, and `CHANGELOG.md`.
2. Run tests and build with `python -m build`; inspect both distributions in `dist/`.
3. Push the version change to main and wait for validation on the exact commit (all supported Python matrix jobs).
4. Run **Create GitHub Release** with the matching stable version tag, exact validated commit SHA, and release notes. It validates version metadata and main-branch CI, refuses a mismatched existing tag, then dispatches the trusted PyPI workflow at the published tag.
5. Confirm **Publish to PyPI** succeeds and the intended version is downloadable from PyPI. The workflow tests and validates the distributions before publishing through PyPI's trusted publisher.

The 0.3.1 Browsers v1-compatible release is guarded to December 29, 2026 (Cairo). Maintainers may initiate it on that day by adding `.github/release-requests/v0.3.1.json` on main containing `tag`, the exact 40-character validated `target` commit SHA, and `notes`. Do not add the marker ahead of time. Normal main pushes only validate source.

A release created by an authorized maintainer also triggers publication; manual publication is permitted only at a published stable tag and verifies its SHA and version metadata.
