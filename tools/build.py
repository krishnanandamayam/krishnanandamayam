"""data/grantha.yaml -> site/index.html + site/data/<script>-<mode>.json

    uv run python -m tools.build

site/app.js, style.css and print.css are hand-written and committed; index.html and data/ are
generated here and are not committed.
"""

from __future__ import annotations

import html
import json
import re
import sys

from tools import inline, render, store
from tools import hk as HK

SITE = store.ROOT / "site"
DEFAULT_MODE = "saraLa"

_LIST_ITEM = re.compile(r"^\(?[A-Za-z0-9]{1,3}[)}.]\s")


def paragraphs(text: str) -> list[str]:
    """Undo the hard wrapping the prose picked up in typesetting; keep real breaks and lists."""
    out: list[str] = []
    prev = ""
    for line in (text or "").split("\n"):
        line = line.strip()
        if not line:
            prev = ""
            continue
        starts_new = not out or not prev or _LIST_ITEM.match(line) or len(prev) < 50 or prev.endswith(":")
        if starts_new:
            out.append(line)
        else:
            out[-1] += " " + line
        prev = line
    return out


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def prose_html(text: str, entry_id: str, field: str, e: dict) -> str:
    """Paragraphs of prose; every inline ``$hk$`` run becomes a span that follows the script."""
    out, n = "", 0
    for para in paragraphs(text):
        if para.startswith("## "):  # a heading inside a preface
            out += f'<h3 class="pfh">{esc(para[3:])}</h3>'
            continue
        out += "<p>"
        for kind, body in inline.split(para):
            if kind == "text":
                out += esc(body)
                continue
            fid = inline.fragment_id(entry_id, field, n)
            n += 1
            out += f'<span class="indic il" data-e="{fid}" data-inline>{esc(" ".join(e[fid]))}</span>'
        out += "</p>"
    return out


def lines_html(lines: list[str]) -> str:
    return "".join(f'<span class="ln"><span class="t">{esc(ln)}</span></span>' for ln in lines)


# --------------------------------------------------------------------------------------


def title_id(verse) -> str:
    return f"{verse['id']}.title"


def box_hk(entry) -> list[tuple[str, str]]:
    """(id, hk) for the Indic words of a verse's boxed header: the note, then the terms."""
    box = entry.get("box") or {}
    out = []
    if box.get("note"):
        out.append((f"{entry['id']}.box.note", box["note"]["hk"]))
    out += [(f"{entry['id']}.box.{n}", term["hk"]) for n, term in enumerate(box.get("terms") or [])]
    return out


def tel_id(verse) -> str:
    """The id of a dual verse's Telugu version (hk_te)."""
    return f"{verse['id']}.tel"


def telugu_ids(doc) -> set[str]:
    """Ids of Telugu text: always shown in saraLa form, whatever the reader's switch says."""
    out = set()
    for e in store.entries(doc):
        if store.is_telugu(e) and e.get("hk"):
            out.add(e["id"])
        if store.is_dual(e):
            out.add(tel_id(e))
    return out


def hk_entries(doc) -> list[tuple[str, str]]:
    """(id, hk) for everything that follows the script switch."""
    out = [("title", doc["title"]["hk"])]
    author = (doc["title"].get("author") or {}).get("hk")
    if author:
        out.append(("author", author))
    for e in store.entries(doc):
        if e.get("hk"):
            out.append((e["id"], e["hk"]))
        if store.is_dual(e):
            out.append((tel_id(e), e["hk_te"]))
        if e.get("title"):
            out.append((title_id(e), e["title"]))
        out += box_hk(e)
        out += inline.entry_fragments(e)
    return out


def render_script(pairs: list[tuple[str, str]], te_ids: set[str], sc: dict) -> dict[str, dict]:
    """{mode: {"ui": [...], "e": {id: lines}}} for one script. Telugu text is rendered once, in
    saraLa, and put in both modes. A dual verse's Telugu version only goes into the Telugu script."""
    pairs = [(i, t) for i, t in pairs if sc["id"] == "telugu" or not i.endswith(".tel")]
    te = [(i, t) for i, t in pairs if i in te_ids]
    rest = [(i, t) for i, t in pairs if i not in te_ids]
    te_done = dict(zip([i for i, _ in te], render.render_many([t for _, t in te], sc["id"], "saraLa")))
    out = {}
    for mode in render.MODES:
        rendered = render.render_many([t for _, t in rest] + ["saraLa", "zuddha"], sc["id"], mode)
        out[mode] = {
            "ui": {"saraLa": rendered[-2][0], "zuddha": rendered[-1][0]},
            "e": {**dict(zip([i for i, _ in rest], rendered[:-2])), **te_done},
        }
    return out


SHORT_LINES = 40  # HK characters: lines this short are shown together when a danda ends the first
_SINGLE_DANDA = re.compile(r"(?<![.|])[.|]\s*$")


def join_short(hk: str, lines: list[str], limit: int = SHORT_LINES) -> list[str]:
    """Show very short lines together: a line that ends in a single danda is followed on the same
    line by the next one while the two together are at most ``limit`` HK characters. A line that
    ends in a double danda, or an empty line, always ends the group. ``hk`` is the verse as
    written; ``lines`` its rendition, one per display line."""
    src = [s.strip() for s in HK.split_lines(hk)]
    if len(src) != len(lines):
        return lines
    out: list[str] = []
    prev = ""  # the HK of the group being built
    for s, shown in zip(src, lines):
        if out and s and prev and _SINGLE_DANDA.search(prev) and len(prev) + 1 + len(s) <= limit:
            out[-1] += " " + shown
            prev += " " + s
        else:
            out.append(shown)
            prev = s
    return out


def build_data(doc) -> dict[tuple[str, str], dict]:
    (SITE / "data").mkdir(parents=True, exist_ok=True)
    pairs = hk_entries(doc)
    verse_hk = {i: t for i, t in pairs if i in {e["id"] for e in store.entries(doc) if e["type"] == "verse"} or i.endswith(".tel")}
    te_ids = telugu_ids(doc)
    built = {}
    for sc in render.config()["script"]:
        for mode, part in render_script(pairs, te_ids, sc).items():
            for i, hk in verse_hk.items():
                if i in part["e"]:
                    part["e"][i] = join_short(hk, part["e"][i])
            data = {"script": sc["id"], "mode": mode, **part}
            path = SITE / "data" / f"{sc['id']}-{mode}.json"
            path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            built[(sc["id"], mode)] = data
    return built


def sections(doc):
    """Group items: [(section_or_None, [verses])]."""
    groups = [(None, [])]
    for it in doc["items"]:
        if it["type"] == "section":
            groups.append((it, []))
        else:
            groups[-1][1].append(it)
    return [g for g in groups if g[0] is not None or g[1]]


def verse_range(verses) -> str:
    nos = [v["no"] for v in verses if v.get("no")]
    if not nos:
        return ""
    return nos[0] if len(nos) == 1 else f"{nos[0]}–{nos[-1]}"


def box_html(v, head: str, e) -> str:
    """A verse's boxed header: its title, an English line and a note inside the border, then a
    row of terms below it, each with its English underneath."""
    box = v["box"]
    ids = iter(i for i, _ in box_hk(v))

    def indic(tag: str) -> str:
        i = next(ids)
        return f'<{tag} class="indic" data-e="{i}" data-inline>{esc(" ".join(e[i]))}</{tag}>'

    inside = head
    if box.get("en"):
        inside += f'<p class="box-en">{esc(box["en"])}</p>'
    if box.get("note"):
        en = box["note"].get("en")
        inside += f'<p class="box-note">{indic("span")}{f" ({esc(en)})" if en else ""}</p>'
    terms = "".join(
        f'<li>{indic("span")}<span class="term-en">{esc(t.get("en") or "")}</span></li>'
        for t in box.get("terms") or []
    )
    return f'<div class="boxed">{inside}</div>' + (f'<ul class="terms">{terms}</ul>' if terms else "")


TELUGU_TAG = '<span class="lang-tag" lang="te">తెలుగు</span>'


def verse_html(v, e) -> str:
    no = esc(v.get("no") or "")
    meanings = ""
    for lang, label in (("en", "English"), ("te", "తెలుగు")):
        if (v.get(lang) or "").strip():
            meanings += (
                f'<details class="m m-{lang}"><summary>{label}</summary>'
                f'<div class="m-body" lang="{lang}">{prose_html(v[lang], v["id"], lang, e)}</div></details>'
            )
    num = f'<a class="no" href="#{v["id"]}" title="Link to verse {no}">{no}</a>' if no else ""
    head = ""
    if v.get("title"):
        tid = title_id(v)
        head = f'<h3 class="vtitle indic" data-e="{tid}" data-inline>{esc(" ".join(e[tid]))}</h3>'
    if v.get("box"):
        head = box_html(v, head, e)

    # the old ids of verses merged into this one: links to them still land here
    anchors = "".join(f'<span id="{esc(m["id"])}"></span>' for m in store.merged_of(v))
    classes = "verse"
    lines = ""
    if store.is_dual(v):
        classes += " dual-verse"
        sa = ""
        if v.get("hk"):
            sa = (
                '<div class="col col-sa"><span class="col-tag" lang="te">సంస్కృతం</span>'
                f'<div class="lines indic" data-e="{v["id"]}">{lines_html(e[v["id"]])}</div></div>'
            )
        old_no = " · ".join(esc(m["no"]) for m in store.merged_of(v) if m["no"])
        te_no = f'<span class="col-no">{old_no}</span>' if old_no else ""
        tid = tel_id(v)
        lines = (
            f'<div class="dual{"" if sa else " no-sa"}">{sa}'
            f'<div class="col col-te" lang="te"><span class="col-tag" lang="te">తెలుగు</span>{te_no}'
            f'<div class="lines indic" data-e="{tid}">{lines_html(e[tid])}</div></div></div>'
        )
    elif v.get("hk"):  # a verse can be a header and nothing else
        if store.is_telugu(v):
            classes += " te-verse"
            head = TELUGU_TAG + head
        lines = f'<div class="lines indic" data-e="{v["id"]}">{lines_html(e[v["id"]])}</div>'
    return (
        f'<article class="{classes}" id="{v["id"]}">{anchors}{num}{head}{lines}'
        f'<div class="meanings">{meanings}</div></article>'
    )


def toc_titles(verses, e) -> str:
    """The verses of a section that carry their own header, as a nested contents list."""
    rows = ""
    for v in verses:
        if v.get("title"):
            tid = title_id(v)
            rows += (
                f'<li><a href="#{v["id"]}"><span class="indic" data-e="{tid}" data-inline>'
                f'{esc(" ".join(e[tid]))}</span></a> <span class="toc-range">{esc(v.get("no") or "")}</span></li>'
            )
    return f'<ol class="toc-sub">{rows}</ol>' if rows else ""


def live_blocks(doc, lang):
    """Preface blocks that have something in them (the editor can leave empty ones behind)."""
    return [b for b in doc["prefaces"][lang]["blocks"] if str(b.get("hk") or b.get("text") or "").strip()]


def preface_html(doc, lang, e) -> str:
    pf = doc["prefaces"][lang]
    blocks = live_blocks(doc, lang)
    if not blocks:
        return ""
    body = ""
    for b in blocks:
        if b["type"] == "sloka":
            body += f'<blockquote class="lines indic" data-e="{b["id"]}">{lines_html(e[b["id"]])}</blockquote>'
        else:
            body += f'<div class="prose" lang="{lang}">{prose_html(b["text"], b["id"], "text", e)}</div>'
    return (
        f'<section class="preface" id="preface-{lang}" data-part="preface-{lang}">'
        f'<h2 lang="{lang}">{esc(pf["title"])}</h2>{body}</section>'
    )


def build_html(doc, data) -> str:
    cfg = render.config()
    default = cfg["default"]
    e = data[(default, DEFAULT_MODE)]["e"]
    sc = render.script(default)

    toc, body = "", ""
    for lang in ("en", "te"):
        if live_blocks(doc, lang):
            toc += (
                f'<li data-toc="preface-{lang}"><div class="toc-row"><a href="#preface-{lang}" lang="{lang}">'
                f'{esc(doc["prefaces"][lang]["title"])}</a></div></li>'
            )
    part_list = []
    for n, (sec, verses) in enumerate(sections(doc)):
        sid = sec["id"] if sec else "s00"
        rng = verse_range(verses)
        if sec:
            head = f'<h2 class="indic" data-e="{sid}">{lines_html(e[sid])}</h2>'
            if sec.get("en"):
                head += f'<p class="sec-en">{esc(sec["en"])}</p>'
            toc_label = f'<span class="indic" data-e="{sid}" data-inline>{esc(" ".join(e[sid]))}</span>'
            if sec.get("en"):
                toc_label += f' <span class="toc-en">{esc(sec["en"])}</span>'
            plain = sec.get("en") or HK.unbrace(sec["hk"]).replace("\n", " ")
        else:
            head = ""
            toc_label = '<span class="toc-en">Opening verses</span>'
            plain = "Opening verses"
        toc += (
            f'<li data-toc="{sid}"><div class="toc-row"><a href="#{sid}">{toc_label}</a> '
            f'<span class="toc-range">{esc(rng)}</span></div>{toc_titles(verses, e)}</li>'
        )
        part_list.append({"id": sid, "label": plain, "range": rng})
        body += (
            f'<section class="sec" id="{sid}" data-part="{sid}">{head}'
            + "".join(verse_html(v, e) for v in verses)
            + "</section>"
        )

    title = doc["title"]
    author = title.get("author") or {}
    author_html = ""
    if author.get("hk"):
        author_html += f'<p class="author indic" data-e="author">{lines_html(e["author"])}</p>'
    if author.get("en"):
        author_html += f'<p class="author-en">{esc(author["en"])}</p>'

    client_cfg = {
        "default": default,
        "defaultMode": DEFAULT_MODE,
        "scripts": [
            {k: s.get(k) for k in ("id", "label", "english", "lang", "font", "roman")} for s in cfg["script"]
        ],
        "parts": part_list,
        "prefaces": [lang for lang in ("en", "te") if live_blocks(doc, lang)],
        "hasTe": any((v.get("te") or "").strip() for v in doc["items"] if v["type"] == "verse"),
    }
    options = "".join(
        f'<option value="{s["id"]}">{esc(s["label"])} · {esc(s["english"])}</option>' for s in cfg["script"]
    )
    template = (SITE / "template.html").read_text(encoding="utf-8")
    return (
        template.replace("{{TITLE_EN}}", esc(title["en"]))
        .replace("{{TITLE_LINES}}", lines_html(e["title"]))
        .replace("{{AUTHOR}}", author_html)
        .replace("{{LANG}}", sc["lang"])
        .replace("{{SCRIPT_OPTIONS}}", options)
        .replace("{{TOC}}", toc)
        .replace("{{PREFACES}}", preface_html(doc, "en", e) + preface_html(doc, "te", e))
        .replace("{{BODY}}", body)
        .replace("{{CONFIG}}", json.dumps(client_cfg, ensure_ascii=False).replace("</", "<\\/"))
    )


def build(quiet: bool = False) -> None:
    doc = store.load()
    data = build_data(doc)
    (SITE / "index.html").write_text(build_html(doc, data), encoding="utf-8")
    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    if not quiet:
        n = sum(1 for it in doc["items"] if it["type"] == "verse")
        print(f"built site/: {n} verses x {len(data)} script renditions")


if __name__ == "__main__":
    build(quiet="-q" in sys.argv)
