"""Reads the index the Swift compiler writes while building (`swift build --enable-index-store`).

Start:  from index_store_reader import IndexStore
        IndexStore(Path(".build/…/index/store")).occurrences(inside=Path.cwd())
Needs:  Python 3.10 or newer and a Swift toolchain, which ships the index reader libIndexStore
        (Xcode on macOS, swift.org on Linux)
The index knows every declaration and every place that uses it, with the exact symbol, so a
property called `bytes` is never confused with another one of the same name. This module calls
the reader's C functions directly (see indexstore.h in the Swift sources), so nothing is installed.
"""

import ctypes
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from enum import IntEnum, IntFlag
from pathlib import Path

# MARK: Settings: the numbers the C library uses


class Role(IntFlag):
    """How an occurrence touches its symbol; one occurrence can have several roles. The ones
    ending in _OF or _BY describe the occurrence's relations to other symbols."""

    DECLARATION = 1 << 0
    DEFINITION = 1 << 1
    REFERENCE = 1 << 2
    READ = 1 << 3
    WRITE = 1 << 4
    CALL = 1 << 5
    DYNAMIC = 1 << 6  # a call through a protocol or an overridable method
    ADDRESS_OF = 1 << 7
    IMPLICIT = 1 << 8  # written by the compiler or a macro, not in the source
    CHILD_OF = 1 << 9  # a member of a type
    BASE_OF = 1 << 10  # a protocol or class another type builds on
    OVERRIDE_OF = 1 << 11  # an override, or the fulfillment of a protocol requirement
    RECEIVED_BY = 1 << 12
    CALLED_BY = 1 << 13
    EXTENDED_BY = 1 << 14
    ACCESSOR_OF = 1 << 15  # a getter, setter or observer of a property
    CONTAINED_BY = 1 << 16
    INTERFACE_BUILDER_TYPE_OF = 1 << 17
    SPECIALIZATION_OF = 1 << 18


ALL_NAMED_ROLES = sum(Role)  # roles a newer toolchain adds are dropped until they are named here


class Kind(IntEnum):
    """What a symbol is: every kind the library names. Occurrence.kind stays a plain number, so a
    kind a newer toolchain adds still arrives; compare it with these, never convert it blindly."""

    UNKNOWN = 0
    MODULE = 1
    NAMESPACE = 2
    NAMESPACE_ALIAS = 3
    MACRO = 4
    ENUM = 5
    STRUCT = 6
    CLASS = 7
    PROTOCOL = 8
    EXTENSION = 9
    UNION = 10
    TYPE_ALIAS = 11
    FUNCTION = 12
    VARIABLE = 13
    FIELD = 14
    ENUM_CASE = 15
    INSTANCE_METHOD = 16
    CLASS_METHOD = 17
    STATIC_METHOD = 18
    INSTANCE_PROPERTY = 19
    CLASS_PROPERTY = 20
    STATIC_PROPERTY = 21
    INITIALIZER = 22
    DESTRUCTOR = 23  # `deinit` in Swift
    CONVERSION_FUNCTION = 24
    PARAMETER = 25
    USING = 26
    CONCEPT = 27
    COMMENT_TAG = 1000


class Accessor(IntEnum):
    """The subkinds that mark the hidden functions behind a property."""

    GETTER = 3
    SETTER = 4
    WILL_SET = 1000
    DID_SET = 1001
    ADDRESSOR = 1002
    MUTABLE_ADDRESSOR = 1003
    READ = 1014
    MODIFY = 1015
    INIT = 1016
    BORROW = 1017
    MUTATE = 1018


RECORD = 2  # a unit (one compiled file) depends on records: the symbols of each source file


# MARK: What the index tells


@dataclass(frozen=True)
class Relation:
    roles: Role
    unique_name: str  # of the related symbol


@dataclass(frozen=True)
class Occurrence:
    """One place in a file where a symbol is declared or used."""

    unique_name: str  # the symbol's name across the whole program (the index calls it USR)
    name: str  # as written, with argument labels for functions: "toggle()"
    kind: int
    subkind: int
    roles: Role
    path: Path
    line: int
    column: int  # counted from 1, in UTF-8 bytes
    relations: tuple[Relation, ...]

    def related(self, role: Role) -> list[str]:
        """The unique names of the symbols this occurrence relates to in the given way."""
        return [relation.unique_name for relation in self.relations if relation.roles & role]

    def is_accessor(self) -> bool:
        return self.subkind in Accessor


# MARK: The C library


class CText(ctypes.Structure):
    """A text from the library: a pointer and a length, without a closing zero."""

    _fields_ = [("data", ctypes.c_char_p), ("length", ctypes.c_size_t)]

    def text(self) -> str:
        # A byte outside UTF-8 must not raise: an exception inside a callback would be swallowed
        # by ctypes and end the walk early. os.fsencode turns such a text back into its bytes.
        return os.fsdecode(ctypes.string_at(self.data, self.length)) if self.length else ""


POINTER = ctypes.c_void_p
TEXT = ctypes.c_char_p
YES_OR_NO = ctypes.c_bool
NUMBER = ctypes.c_uint64
LINE_OR_COLUMN = ctypes.POINTER(ctypes.c_uint)
TIME_PART = ctypes.POINTER(ctypes.c_int64)  # seconds or nanoseconds of a moment
# The library hands each item to a function of ours; it returns True to go on.
NAME_VISITOR = ctypes.CFUNCTYPE(YES_OR_NO, POINTER, CText)
ITEM_VISITOR = ctypes.CFUNCTYPE(YES_OR_NO, POINTER, POINTER)

# Every C function used here (without the prefix indexstore_): its arguments and its result.
FUNCTIONS = {
    "store_create": ([TEXT, POINTER], POINTER),
    "store_dispose": ([POINTER], None),
    "store_units_apply_f": ([POINTER, ctypes.c_uint, POINTER, NAME_VISITOR], YES_OR_NO),
    "unit_reader_create": ([POINTER, TEXT, POINTER], POINTER),
    "unit_reader_dispose": ([POINTER], None),
    "unit_reader_get_modification_time": ([POINTER, TIME_PART, TIME_PART], None),
    "unit_reader_dependencies_apply_f": ([POINTER, POINTER, ITEM_VISITOR], YES_OR_NO),
    "unit_dependency_get_kind": ([POINTER], ctypes.c_int),
    "unit_dependency_get_name": ([POINTER], CText),
    "unit_dependency_get_filepath": ([POINTER], CText),
    "record_reader_create": ([POINTER, TEXT, POINTER], POINTER),
    "record_reader_dispose": ([POINTER], None),
    "record_reader_occurrences_apply_f": ([POINTER, POINTER, ITEM_VISITOR], YES_OR_NO),
    "occurrence_get_symbol": ([POINTER], POINTER),
    "occurrence_get_roles": ([POINTER], NUMBER),
    "occurrence_get_line_col": ([POINTER, LINE_OR_COLUMN, LINE_OR_COLUMN], None),
    "occurrence_relations_apply_f": ([POINTER, POINTER, ITEM_VISITOR], YES_OR_NO),
    "symbol_relation_get_roles": ([POINTER], NUMBER),
    "symbol_relation_get_symbol": ([POINTER], POINTER),
    "symbol_get_usr": ([POINTER], CText),
    "symbol_get_name": ([POINTER], CText),
    "symbol_get_kind": ([POINTER], ctypes.c_int),
    "symbol_get_subkind": ([POINTER], ctypes.c_int),
}


def library_path() -> Path:
    """libIndexStore beside the swift that builds the code: the one Xcode picks on macOS, the
    first on PATH elsewhere. It lives in <toolchain>/lib, and swift in <toolchain>/bin."""
    if sys.platform == "darwin":
        found = subprocess.run(["xcrun", "--find", "swift"], capture_output=True, text=True)
        swift, name = found.stdout.strip(), "libIndexStore.dylib"
    else:
        swift, name = shutil.which("swift") or "", "libIndexStore.so"
    if not swift:
        raise RuntimeError("no Swift toolchain found: install Xcode or Swift from swift.org")
    return Path(swift).resolve().parents[1] / "lib" / name


class Library:
    """libIndexStore from the Swift toolchain. Each C function is called by its short name:
    `library.store_create(…)` calls indexstore_store_create."""

    def __init__(self):
        self.library = ctypes.CDLL(str(library_path()))
        for name, (arguments, result) in FUNCTIONS.items():
            function = getattr(self.library, f"indexstore_{name}")
            function.argtypes = arguments
            function.restype = result

    def __getattr__(self, name: str):
        return getattr(self.library, f"indexstore_{name}")


# MARK: Reading the store


class IndexStore:
    """One index store folder, such as .build/debug/index/store; occurrences() reads it. Each
    call reads the store again, so it sees the newest build."""

    def __init__(self, folder: Path):
        self.library = Library()
        self.store = self.library.store_create(os.fsencode(folder), None)
        if not self.store:
            raise RuntimeError(f"no index store in {folder}")

    def __del__(self) -> None:
        if getattr(self, "store", None):  # missing when __init__ stopped early
            self.library.store_dispose(self.store)

    def occurrences(self, inside: Path) -> list[Occurrence]:
        """Every occurrence in the files below `inside`; the system's own files are skipped, and so
        are files that were renamed or deleted since the index was written. The index holds
        absolute paths, so a relative `inside` counts from the current folder."""
        inside = Path(inside).resolve()
        found = []
        for record, path in self.records().items():
            if path.is_relative_to(inside) and path.exists():
                found += self.occurrences_in_record(record, path)
        return found

    def records(self) -> dict[str, Path]:
        """The record of each source file, from the newest unit that compiled it. The store keeps
        the units of earlier builds too, so after a module was renamed a file would else be read
        twice, once with its symbols under the old name."""
        newest: dict[Path, tuple[tuple[int, int], str]] = {}
        for unit in self.units():
            reader = self.library.unit_reader_create(self.store, os.fsencode(unit), None)
            if not reader:  # unreadable, or still being written by a build
                continue
            self.note_newest_records(reader, newest)
            self.library.unit_reader_dispose(reader)
        return {record: path for path, (_, record) in newest.items()}

    def note_newest_records(self, reader, newest: dict[Path, tuple[tuple[int, int], str]]) -> None:
        """Writes into `newest` each source file of this unit whose record is newer than the one
        noted so far, keyed by the file, with the unit's time and the record's name."""
        seconds, nanoseconds = ctypes.c_int64(), ctypes.c_int64()
        self.library.unit_reader_get_modification_time(
            reader, ctypes.byref(seconds), ctypes.byref(nanoseconds))
        written = (seconds.value, nanoseconds.value)

        def note_record(_, dependency) -> bool:
            if self.library.unit_dependency_get_kind(dependency) != RECORD:
                return True
            path = Path(self.library.unit_dependency_get_filepath(dependency).text())
            if path not in newest or newest[path][0] < written:
                newest[path] = (written, self.library.unit_dependency_get_name(dependency).text())
            return True

        self.library.unit_reader_dependencies_apply_f(reader, None, ITEM_VISITOR(note_record))

    def units(self) -> list[str]:
        units = []

        def note_unit(_, name: CText) -> bool:
            units.append(name.text())
            return True

        self.library.store_units_apply_f(self.store, False, None, NAME_VISITOR(note_unit))
        return units

    def occurrences_in_record(self, record: str, path: Path) -> list[Occurrence]:
        found = []

        def note_occurrence(_, occurrence) -> bool:
            found.append(self.occurrence(occurrence, path))
            return True

        reader = self.library.record_reader_create(self.store, os.fsencode(record), None)
        if not reader:  # unreadable, or still being written by a build
            return found
        self.library.record_reader_occurrences_apply_f(
            reader, None, ITEM_VISITOR(note_occurrence))
        self.library.record_reader_dispose(reader)
        return found

    def occurrence(self, occurrence, path: Path) -> Occurrence:
        symbol = self.library.occurrence_get_symbol(occurrence)
        line, column = ctypes.c_uint(), ctypes.c_uint()
        self.library.occurrence_get_line_col(occurrence, ctypes.byref(line), ctypes.byref(column))
        return Occurrence(
            unique_name=self.library.symbol_get_usr(symbol).text(),
            name=self.library.symbol_get_name(symbol).text(),
            kind=self.library.symbol_get_kind(symbol),
            subkind=self.library.symbol_get_subkind(symbol),
            roles=Role(self.library.occurrence_get_roles(occurrence) & ALL_NAMED_ROLES),
            path=path,
            line=line.value,
            column=column.value,
            relations=self.relations(occurrence),
        )

    def relations(self, occurrence) -> tuple[Relation, ...]:
        relations = []

        def note_relation(_, relation) -> bool:
            related_symbol = self.library.symbol_relation_get_symbol(relation)
            roles = self.library.symbol_relation_get_roles(relation) & ALL_NAMED_ROLES
            relations.append(Relation(
                Role(roles), self.library.symbol_get_usr(related_symbol).text()))
            return True

        self.library.occurrence_relations_apply_f(occurrence, None, ITEM_VISITOR(note_relation))
        return tuple(relations)
