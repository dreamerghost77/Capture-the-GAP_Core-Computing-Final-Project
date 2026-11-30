# Repository workflow

- The user has authorized committing and pushing completed updates to GitHub. After implementing and validating a requested change, commit the related code, tests, documentation, and reusable source data, then push to `origin/main` with a normal fast-forward push.
- Check the working tree and remote history first. Preserve unrelated work and integrate remote changes safely. Never force-push or overwrite remote commits.
- Keep credentials, virtual environments, caches, and personal campus SQLite databases out of commits.
- Validate Python changes with `python3 -m unittest discover -s . -q`. For web changes, also run `node --check web/app.js`, `node --check web/campus.js`, `node --check web/simple.js`, and `node test_web_state.cjs`; use the existing browser checks when user flows change.
- For GitHub Pages changes, run `python3 -m unittest test_pages -q` and the applicable `tests/browser_pages.py` check. Keep the output limited to public data and verify project-subpath URLs.
- Report the pushed branch and commit. If a push is blocked, preserve the local commit and report the verified cause.
