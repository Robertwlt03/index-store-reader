<p align="center">
  <img src="assets/banner-changelog.svg" alt="Changelog: every release of index-store-reader, newest first." width="100%">
</p>

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-01

### Added

- `IndexStore(folder).occurrences(inside=…)`: every occurrence in the files below a folder, from
  the newest record of each file.
- `Occurrence` with unique name, name, kind, subkind, roles, path, line, column and relations.
- `Role`, `Kind` and `Accessor` with the numbers `libIndexStore` uses.
- Finds `libIndexStore` through Xcode on macOS and beside `swift` on Linux.

[0.1.0]: https://github.com/Robertwlt03/index-store-reader/releases/tag/v0.1.0

<p align="center">
  <img src="assets/banner-footer.svg" alt="index-store-reader, free and open source by Robert Walter" width="480">
</p>
