"""Tests index-store-reader on a tiny Swift package it builds first.

Start:  PYTHONPATH=src python3 -m unittest discover -s Tests
Needs:  a Swift toolchain (the build takes a few seconds the first time)
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from index_store_reader import IndexStore, Kind, Role

PACKAGE = """// swift-tools-version:5.9
import PackageDescription

let package = Package(name: "Demo", targets: [.target(name: "Demo")])
"""
# greet is defined on line 1 and called on line 4.
SOURCE = """func greet() -> String { "hi" }

struct Greeter {
    func run() -> String { greet() }
}
"""


@unittest.skipUnless(shutil.which("swift"), "needs a Swift toolchain")
class IndexStoreReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = Path(tempfile.mkdtemp()).resolve()
        (cls.folder / "Sources" / "Demo").mkdir(parents=True)
        (cls.folder / "Package.swift").write_text(PACKAGE)
        (cls.folder / "Sources" / "Demo" / "Demo.swift").write_text(SOURCE)
        subprocess.run(["swift", "build", "--package-path", str(cls.folder),
                        "--enable-index-store"], check=True, capture_output=True)
        store = next(cls.folder.glob(".build/**/index/store"))
        cls.occurrences = IndexStore(store).occurrences(inside=cls.folder / "Sources")

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.folder)

    def greet(self, role: Role):
        return [occurrence for occurrence in self.occurrences
                if occurrence.name == "greet()" and occurrence.roles & role]

    def test_finds_the_definition(self) -> None:
        [definition] = self.greet(Role.DEFINITION)
        self.assertEqual(definition.kind, Kind.FUNCTION)
        self.assertEqual((definition.path.name, definition.line), ("Demo.swift", 1))

    def test_finds_the_call_and_who_calls(self) -> None:
        [call] = self.greet(Role.CALL)
        self.assertEqual(call.line, 4)
        self.assertTrue(call.roles & Role.REFERENCE)
        self.assertEqual(len(call.related(Role.CALLED_BY)), 1)  # Greeter.run()

    def test_files_outside_are_left_out(self) -> None:
        store = next(self.folder.glob(".build/**/index/store"))
        self.assertEqual(IndexStore(store).occurrences(inside=self.folder / "Tests"), [])

    def test_a_relative_folder_counts_from_here(self) -> None:
        store = next(self.folder.glob(".build/**/index/store"))
        here = Path.cwd()
        os.chdir(self.folder)
        try:
            relative = IndexStore(store).occurrences(inside=Path("Sources"))
        finally:
            os.chdir(here)
        self.assertEqual(len(relative), len(self.occurrences))

    def test_a_missing_store_is_named(self) -> None:
        with self.assertRaises(RuntimeError):
            IndexStore(self.folder / "no-store-here")


if __name__ == "__main__":
    unittest.main()
