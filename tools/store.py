"""Read and write data/grantha.yaml, the ground truth.

Writing goes through ruamel's round-trip mode, so saving one verse from the editor leaves every
other line of the file byte-for-byte as it was and `git diff` shows only what was edited.
"""

from __future__ import annotations

import re
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError
from ruamel.yaml.scalarstring import LiteralScalarString

ROOT = Path(__file__).resolve().parent.parent
GRANTHA = ROOT / "data" / "grantha.yaml"


def _yaml() -> YAML:
    y = YAML()  # round-trip
    y.width = 100_000  # never re-wrap a long line
    y.indent(mapping=2, sequence=4, offset=2)
    y.preserve_quotes = True
    return y


def text(s: str):
    """A string as it should sit in the file: block literal when it has line breaks."""
    s = (s or "").strip("\n")
    return LiteralScalarString(s) if "\n" in s else s


class DataFileError(Exception):
    """grantha.yaml cannot be read. `conflicts` lists unresolved git merge hunks, if that is why."""

    def __init__(self, message: str, conflicts: list[dict] | None = None):
        super().__init__(message)
        self.conflicts = conflicts or []


_MARKER = re.compile(r"^(<<<<<<< |=======$|>>>>>>> )", re.M)


def conflicts_in(text: str) -> list[dict]:
    """Unresolved merge hunks: the line each starts on and the verse (entry id) it sits in."""
    lines = text.splitlines()
    out = []
    for i, ln in enumerate(lines):
        if ln.startswith("<<<<<<< "):
            entry = next((m.group(1) for j in range(i - 1, -1, -1) if (m := re.match(r"\s*(?:- )?id: (\S+)", lines[j]))), None)
            out.append({"line": i + 1, "id": entry})
    return out


def load(path: Path = GRANTHA):
    text = path.read_text(encoding="utf-8")
    if _MARKER.search(text):
        hunks = conflicts_in(text)
        raise DataFileError(f"{path.name} has {len(hunks)} unresolved merge conflict(s)", hunks)
    try:
        return _yaml().load(text)
    except YAMLError as err:
        raise DataFileError(f"{path.name} is not valid YAML: {err}") from err


def save(doc, path: Path = GRANTHA) -> None:
    tmp = path.with_suffix(".yaml.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        _yaml().dump(doc, f)
    tmp.replace(path)


def entries(doc):
    """Every editable entry: preface blocks first, then sections and verses, in reading order."""
    for lang in ("en", "te"):
        for block in doc["prefaces"][lang]["blocks"]:
            yield block
    yield from doc["items"]


def find(doc, entry_id: str):
    for e in entries(doc):
        if e["id"] == entry_id:
            return e
    raise KeyError(entry_id)


def set_title(verse, title: str) -> None:
    """A verse's own header (HK). Kept just before `hk`; the key is absent when there is none."""
    title = (title or "").strip()
    if not title:
        verse.pop("title", None)
    elif "title" in verse:
        verse["title"] = title
    else:
        keys = list(verse.keys())
        verse.insert(keys.index("hk") if "hk" in keys else len(keys), "title", title)


_INLINE_HK = re.compile(r"(?<!\\)\$[^$\n]+?(?<!\\)\$")
_TELUGU = re.compile(r"[\u0c00-\u0c7f]")
_LATIN = re.compile(r"[A-Za-z]")


def wrong_language(field: str, value: str) -> str | None:
    """Why this text cannot be saved in this meaning field, or None when it can.

    `en` is the English meaning and `te` the Telugu one; a meaning pasted into the other box
    is refused. Inline ``$hk$`` runs are Harvard-Kyoto in either field and are not counted.
    """
    body = _INLINE_HK.sub("", value or "")
    telugu, latin = len(_TELUGU.findall(body)), len(_LATIN.findall(body))
    if field == "en" and telugu:
        return "the English meaning has Telugu text in it"
    if field == "te" and latin > telugu:
        return "the Telugu meaning is not in Telugu"
    return None


# --------------------------------------------------------------------------------------
# Dual (Sanskrit + Telugu) and Telugu-marked verses
#
#   lang: te        the verse is in Telugu (its hk is Telugu): always shown in saraLa form
#   hk_te: ...      the Telugu version (HK) of a dual verse; `hk` stays the Sanskrit
#   dual: true      show hk_te beside hk, in Telugu script only
#   merged: [...]   verses folded into this one ({id, no}); their ids and numbers still work
# --------------------------------------------------------------------------------------


def set_key(entry, key: str, value, after: tuple[str, ...] = ("hk", "title", "no", "id")) -> None:
    """Set `key`, placing a new one right after the first of `after` that the entry has.
    A value of None removes the key. An existing key keeps its place."""
    if value is None:
        entry.pop(key, None)
    elif key in entry:
        entry[key] = value
    else:
        keys = list(entry.keys())
        at = next((keys.index(k) + 1 for k in after if k in keys), len(keys))
        entry.insert(at, key, value)


def is_telugu(entry) -> bool:
    return entry.get("lang") == "te"


def is_dual(entry) -> bool:
    return bool(entry.get("dual")) and bool(str(entry.get("hk_te") or "").strip())


def merged_of(entry) -> list[dict]:
    return [{"id": str(m["id"]), "no": str(m.get("no") or "")} for m in (entry.get("merged") or [])]


def resolve(doc, entry_id: str):
    """The entry with this id, or the verse an old id was merged into."""
    for e in entries(doc):
        if e["id"] == entry_id or any(m["id"] == entry_id for m in merged_of(e)):
            return e
    raise KeyError(entry_id)


def merge_dual(doc, entry_id: str) -> dict:
    """Fold the verse after `entry_id` into it as its Telugu version.

    The next verse's hk becomes this verse's `hk_te` and `dual` is switched on. This verse keeps
    its number, header and meanings (the other's are copied only where this verse has none). The
    other verse is removed, but its id and number are kept in `merged`, so links and searches
    for the old number still reach the merged verse.
    """
    items = doc["items"]
    i = next((n for n, it in enumerate(items) if it["id"] == entry_id), None)
    if i is None:
        raise KeyError(entry_id)
    a = items[i]
    b = items[i + 1] if i + 1 < len(items) else None
    if a["type"] != "verse" or b is None or b["type"] != "verse":
        raise ValueError("a verse can only be merged with the verse right after it")
    if str(a.get("hk_te") or "").strip():
        raise ValueError(f"{a.get('no') or a['id']} already has a Telugu version")
    set_key(a, "hk_te", text(str(b.get("hk") or "")), after=("hk",))
    set_key(a, "dual", True, after=("hk_te",))
    dropped = []
    for field in ("en", "te", "title"):
        mine, theirs = str(a.get(field) or "").strip(), str(b.get(field) or "").strip()
        if field != "title" and not mine and theirs:
            a[field] = text(theirs)
        elif theirs and theirs != mine:
            dropped.append(field)
    absorbed = [{"id": b["id"], "no": str(b.get("no") or "")}] + merged_of(b)
    set_key(a, "merged", absorbed + merged_of(a), after=("dual",))
    del items[i + 1]
    return {"kept": a["id"], "absorbed": b["id"], "dropped": dropped}
