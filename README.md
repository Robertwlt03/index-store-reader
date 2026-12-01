<p align="center">
  <img src="assets/banner-readme.svg" alt="index-store-reader: read the Swift compiler's index from Python." width="100%">
</p>

Reads the index the Swift compiler writes while building, straight from Python: every declaration
and every place that uses it, with the exact symbol behind each name. Nothing to install besides
this one file; it calls the toolchain's own `libIndexStore`.

```python
from pathlib import Path
from index_store_reader import IndexStore, Role

store = IndexStore(next(Path(".build").glob("**/index/store")))
for occurrence in store.occurrences(inside=Path("Sources").resolve()):
    if occurrence.roles & Role.CALL:
        print(f"{occurrence.path.name}:{occurrence.line} calls {occurrence.name}")
```

## <img src="assets/icons/features.svg" height="33" align="absmiddle" alt="">What it does

- **Exact symbols:** two properties both called `bytes` are two different symbols, each with its
  unique name (the index calls it USR), so a linter never mixes them up.
- **Every occurrence:** its name as written (`toggle()`), kind (function, property, struct …),
  roles (definition, reference, call, read, write, implicit …), file, line and column.
- **Relations:** who calls a function, which type a member belongs to, what overrides or fulfills
  a protocol requirement.
- **Current files only:** the store keeps units from earlier builds; the reader takes each file's
  newest record and skips files that were deleted or renamed since.
- **No dependencies:** standard library and `ctypes`, nothing compiled, on macOS and Linux.

Good for dead-code finders, architecture rules (which layer may use which), "never call this API
outside that file" checks, or statistics about a codebase.

## <img src="assets/icons/install.svg" height="33" align="absmiddle" alt="">Install

Python 3.10 or newer and a Swift toolchain (Xcode on macOS, Swift from swift.org on Linux):

```bash
pip install git+https://github.com/Robertwlt03/index-store-reader@v0.1.0
```

## <img src="assets/icons/use.svg" height="33" align="absmiddle" alt="">Use

1. Build with the index switched on:

   ```bash
   swift build --enable-index-store
   ```

2. Read it. `inside` limits the result to your own files, so the system's and the dependencies'
   symbols stay out:

   ```python
   from index_store_reader import IndexStore, Kind, Role

   for occurrence in store.occurrences(inside=Path("Sources").resolve()):
       if occurrence.kind == Kind.INSTANCE_METHOD and occurrence.roles & Role.DEFINITION:
           # The unique name of the type the method belongs to, such as s:4Demo7GreeterV
           print(occurrence.name, "in", occurrence.related(Role.CHILD_OF))
   ```

`Occurrence.kind` is a plain number, so a kind a newer toolchain adds still arrives; compare it
with `Kind`. Roles a newer toolchain adds are dropped until they are named in `Role`.

## <img src="assets/icons/how.svg" height="33" align="absmiddle" alt="">How it works

The reader loads `libIndexStore` from the toolchain that `xcrun --find swift` names on macOS, or
from beside the first `swift` on `PATH` on Linux, and calls its C functions through `ctypes`
(see `indexstore.h` in the Swift sources). It walks the store's units, keeps the newest record per
source file, and turns each occurrence into a frozen `Occurrence` dataclass.

## <img src="assets/icons/contribute.svg" height="33" align="absmiddle" alt="">Contribute

Issues and pull requests are welcome. The tests build a tiny Swift package and read its index:

```bash
PYTHONPATH=src python3 -m unittest discover -s Tests
```

## <img src="assets/icons/license.svg" height="33" align="absmiddle" alt="">License

[AGPL-3.0-or-later](LICENSE), Copyright (C) 2026 Robert Walter. Whoever shares a changed
version, or runs one as a service for others, publishes its source code under the same license.

<p align="center">
  <img src="assets/banner-footer.svg" alt="index-store-reader, free and open source by Robert Walter" width="480">
</p>
