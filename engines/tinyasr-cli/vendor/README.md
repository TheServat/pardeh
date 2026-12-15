# Vendored tinyasr

`tinyasr/` is an unmodified copy of the library source of https://github.com/dkaraush/tinyasr at commit
`25cfa0b2a486b4f72b5fd59fdd8c86367a8870b6` (`Cargo.toml`, `LICENSE`, `include/`, `src/`; the models and the web demo are not part of it).
tinyasr is licensed GPL-3.0-or-later, the same licence as Pisheyar's desktop app, so this copy and the helper built from it are
distributed under those terms: this repository is the corresponding source.

Every file was fetched from `raw.githubusercontent.com` at that commit and checked against the git blob SHA-1 of the upstream tree.
To update, replace the folder with the files of a new commit, check the blob hashes the same way, and change the commit here,
in `packaging/notices-manual.md` and in `backend/pardeh/services/localmodels/catalog.py` (the model files are pinned to the same commit).
