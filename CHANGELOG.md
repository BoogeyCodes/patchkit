# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.3.0]

### Added
- **A patch review console** — the web viewer grows into a persistent, multi-patch workspace backed by
  SQLite (`patchkit serve --db patchkit.db`):
  - A **library** of saved patches, each with its summary stats, and a **dashboard** across them:
    totals, churn by language, the busiest files, and an activity timeline.
  - A **review view** per patch: a **unified or side-by-side (split)** rendering, per-file *reviewed*
    tracking with a progress bar, a review note, and the dry-run **apply** panel.
  - A full JSON API: `GET/POST /api/patches`, `GET/DELETE /api/patches/{id}`, `GET /api/stats`, and the
    existing `POST /api/parse` / `POST /api/apply`.
- `patchkit.store.PatchStore` — a thread-safe SQLite library of patches and their review state.
- `patchkit.review` — pure helpers for the split diff model, file-language classification, and the
  cross-patch dashboard statistics.

### Changed
- `patchkit serve` now launches the review console (new `--db` / `--no-seed` flags) and seeds a few
  example patches into an empty library; the Dockerfile keeps the database on a `/data` volume.

## [0.2.0]

### Added
- **A web diff viewer** (`patchkit serve`, the optional `[web]` extra):
  - Paste a unified diff and see it rendered — a summary, a per-file diffstat, and each hunk with
    old/new line numbers and coloured add/remove lines.
  - A dry-run **apply** panel: apply a file's change to pasted content and see the result or the exact
    context-mismatch error.
  - A JSON API: `POST /api/parse` and `POST /api/apply`, sharing the compute with the pages.
  - A `patchkit.view` render model, a `serve` command, and a Dockerfile.
- `Patch.net` — net line change (insertions minus deletions).
- `Patch.paths()` — the list of files a patch touches, which makes it easy to spot when two agent runs
  changed the same file.

### Changed
- The CLI stays dependency-free; the viewer is the optional `[web]` extra.

## [0.1.0]

### Added
- Unified-diff parser with new-file, deletion and rename handling.
- `Patch` model with `summary()` and `stat()`.
- In-memory patch application with context checking.
- `patchkit` CLI to summarise a diff from a file or stdin.
