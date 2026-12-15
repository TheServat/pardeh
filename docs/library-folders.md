# Library folders

Settings > Library shows a list of folders. Exactly one is the **download folder**; the others are **scan folders**.

* **Download folder** (`storage_root` in `settings.json`, empty = `<data>/media`): new downloads, uploads, thumbnails, subtitles,
  sprites and exports are written here. It is the only folder Pisheyar writes to or deletes from (deleting a video). Only files Pisheyar
  created (`videos.owned = 1`: downloads and upload copies) are deleted with their video; a file imported in place is never
  deleted, even when it lies inside the download folder. Existing rows became owned in migration 9 when their file sits in
  `videos/<id>/` or `uploads/`.
* **Scan folders** (`library_folders`): read only. "Rescan folders" indexes the video files found in them in place (absolute
  paths, depth 6, at most 5000 directories per folder, hidden and system folders skipped). Files already in the library are skipped,
  so a rescan is idempotent. Every folder is also searched for Pisheyar's own layout (`videos/<id>/`, `uploads/`), which is how a
  library is recovered after losing the database. Subtitle folders `subs/<n>` are named after database ids, so they are
  recovered **only from the download folder**: a `subs/<n>` found in a scan folder belongs to another install and is ignored.
* **Subtitles**: a track is always written to `<download folder>/subs/<video id>/<lang>.vtt` (unique temp name, atomic replace,
  retried while Windows has the target open). A track the database recorded in a folder that is a scan folder now is still
  read from there and copied into the download folder on the next save (copy-on-write); deleting a track only removes the
  download-folder copy, never a file in a scan folder.
* Existing installs need no migration: their single `storage_root` is simply the download folder and the list of scan folders is empty.

## API (local computer only, same guard as the other settings endpoints)

| Endpoint | |
| --- | --- |
| `GET /api/library/folders` | `{rev, folders: [{path, download, available, writable, free, total, error}]}` |
| `PUT /api/library/folders` | body `{folders, download, rev, create?}`: replaces the whole list. `rev` must equal the stored `library_rev` (409 `folders_changed` otherwise). Errors are `code:path` (`folder_relative`, `folder_missing`, `folder_not_dir`, `folder_unreadable`, `folder_not_writable`, `folder_nested`, `folder_duplicate`, `folder_too_many`, `folder_empty`, `download_not_listed`) |
| `POST /api/library/folders/open` | desktop only: opens one of the listed folders in the file manager |
| `POST /api/library/rescan` | scans all folders; 409 `scan_running` when a scan is active; reports `unavailable` folders |

`PUT /api/settings` ignores `storage_root`, `library_folders` and `library_rev` (the page sends its whole copy back; a stale copy must not overwrite the list).

## Rules and failure handling

* Paths must be absolute. A network path (`\\host\share`) may be added here by the user in Settings, but is refused for
  importing single files everywhere (REST and MCP: opening it would make Windows authenticate to that host). New folders must exist and be readable; the download folder must be writable (a temp file is created to
  prove it) and may be created with `create: true`. Paths are resolved and compared case-insensitively on Windows.
* **Nested folders are rejected** (a folder inside another one would be scanned twice). Duplicates are rejected.
* The download folder cannot be removed: the list must always name one of its folders as the download folder.
* A saved folder that disappears (unplugged drive) stays listed as unavailable; saves that keep it still work, scans skip it and
  report it, and a scan never deletes library entries.
* Concurrency: the revision check and the write happen under the settings lock (compare-and-set), the page queues its saves one
  after another and ignores late responses. One scan runs at a time and it keeps the folder list it started with. A download keeps
  writing in the folder it started in; files outside the current download folder are stored with absolute paths, and relative paths
  stored earlier are looked up in every folder, so a switch never orphans videos or subtitles.
* Desktop shell: the folder dialog is the Tauri dialog plugin (`plugin:dialog|open`, capability `dialog:allow-open` only, the page
  only receives the chosen paths). In a plain browser the page shows a text input instead.
