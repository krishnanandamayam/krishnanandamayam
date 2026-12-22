"""Dual (Sanskrit + Telugu) verses and Telugu-marked verses: data, build, editor API."""

from io import StringIO

import pytest

from tools import build, render, serve, store

DOC_YAML = """\
title: {hk: zrI, en: T}
prefaces: {en: {title: P, blocks: []}, te: {title: Q, blocks: []}}
items:
  - type: verse
    id: v1
    no: 1 (1)
    title: tt
    hk: |-
      zrI kRSNam vande .
    en: One
    te: ఒకటి
  - type: verse
    id: v1-2
    no: 1 (2)
    title: other
    hk: |-
      ahaGkAram vadAmi .
    en: Two
    te: ''
  - type: verse
    id: v2
    no: '2'
    hk: ''
"""


def doc():
    return store._yaml().load(StringIO(DOC_YAML))


def dump(d):
    out = StringIO()
    store._yaml().dump(d, out)
    return out.getvalue()


# ---- store ------------------------------------------------------------------------------


def test_merge_moves_hk_into_hk_te_and_keeps_the_old_number():
    d = doc()
    done = store.merge_dual(d, "v1")
    v = store.find(d, "v1")
    assert str(v["hk_te"]) == "ahaGkAram vadAmi ."
    assert v["dual"] is True and store.is_dual(v)
    assert store.merged_of(v) == [{"id": "v1-2", "no": "1 (2)"}]
    assert [e["id"] for e in d["items"]] == ["v1", "v2"]
    assert done["kept"] == "v1" and done["absorbed"] == ["v1-2"]
    assert "title" in done["dropped"]  # v1 has its own header, the other's is not copied


def test_merge_copies_meanings_only_where_empty():
    d = doc()
    store.find(d, "v1")["te"] = ""
    d["items"][1]["te"] = "రెండు"
    store.merge_dual(d, "v1")
    v = store.find(d, "v1")
    assert str(v["en"]) == "One" and str(v["te"]) == "రెండు"


def test_merge_keys_sit_after_hk():
    d = doc()
    store.merge_dual(d, "v1")
    keys = list(store.find(d, "v1").keys())
    assert keys.index("hk_te") == keys.index("hk") + 1 and keys.index("dual") == keys.index("hk_te") + 1


def test_merge_can_take_several_verses_from_anywhere_and_renumber():
    d = doc()
    d["items"].append(store._yaml().load(StringIO("type: verse\nid: v3\nno: '3'\nhk: second part .\nen: Three\n")))
    store.find(d, "v2")["hk"] = "first part ."
    done = store.merge_dual(d, "v1-2", absorb=["v2", "v3"], number="1")
    v = store.find(d, "v1-2")
    assert str(v["hk_te"]) == "first part .\n\nsecond part ."
    assert [m["id"] for m in store.merged_of(v)] == ["v2", "v3"]
    assert v["no"] == "1" and store.was_of(v) == ["1 (2)"]
    assert [e["id"] for e in d["items"]] == ["v1", "v1-2"] and done["absorbed"] == ["v2", "v3"]


def test_merge_refuses_without_a_verse_after():
    d = doc()
    with pytest.raises(ValueError):
        store.merge_dual(d, "v2")
    store.merge_dual(d, "v1")
    with pytest.raises(ValueError):
        store.merge_dual(d, "v1")  # v2 follows, but v1 already has a Telugu version


def test_resolve_finds_the_verse_by_its_old_id():
    d = doc()
    store.merge_dual(d, "v1")
    assert store.resolve(d, "v1-2")["id"] == "v1"
    with pytest.raises(KeyError):
        store.find(d, "v1-2")


def test_a_merged_file_loads_back_the_same():
    d = doc()
    store.merge_dual(d, "v1")
    again = store._yaml().load(StringIO(dump(d)))
    assert store.merged_of(store.find(again, "v1")) == [{"id": "v1-2", "no": "1 (2)"}]
    assert dump(again) == dump(d)


# ---- editor saves -----------------------------------------------------------------------


def test_switches_are_stored_as_lang_and_dual_and_removed_when_off():
    d = doc()
    assert serve._apply(d, "v1", {"telugu": "1", "dual": "1", "hk_te": "nenu bhaktudanu ."}) == ["hk_te", "telugu", "dual"]
    v = store.find(d, "v1")
    assert v["lang"] == "te" and v["dual"] is True and str(v["hk_te"]) == "nenu bhaktudanu ."
    keys = list(v.keys())
    assert keys.index("lang") < keys.index("hk") and keys.index("hk_te") == keys.index("hk") + 1
    serve._apply(d, "v1", {"telugu": "", "dual": "", "hk_te": ""})
    assert not {"lang", "dual", "hk_te"} & set(store.find(d, "v1").keys())


def test_every_verse_offers_the_switches_sections_do_not():
    d = doc()
    assert {"telugu", "dual", "hk_te"} <= set(serve.fields_of(store.find(d, "v1")))
    section = store._yaml().load(StringIO("type: section\nid: s1\nhk: x\nen: ''\n"))
    assert not {"telugu", "dual", "hk_te"} & set(serve.fields_of(section))


def test_preview_of_telugu_text_is_always_saraLa():
    zud = serve.api_preview({"hk": "ahaGkAram", "script": "telugu", "mode": "zuddha"})["lines"]
    tel = serve.api_preview({"hk": "ahaGkAram", "script": "telugu", "mode": "zuddha", "telugu": True})["lines"]
    assert "ఙ" in zud[0] and "ఙ" not in tel[0] and "ం" in tel[0]


# ---- build ------------------------------------------------------------------------------


def verse(**kw):
    return {"type": "verse", "id": "v9", "no": "9", "hk": "", "en": "", "te": "", **kw}


def e_for(*ids):
    return {i: ["x"] for i in ids}


def test_dual_verse_has_both_columns_tags_and_the_old_anchor():
    v = verse(hk="a", hk_te="b", dual=True, merged=[{"id": "v9-2", "no": "9 (2)"}])
    html = build.verse_html(v, e_for("v9", "v9.tel"))
    assert 'class="verse dual-verse"' in html and 'class="dual"' in html
    assert 'class="col col-sa"' in html and 'class="col col-te"' in html
    assert "సంస్కృతం" in html and "తెలుగు" in html
    assert '<span id="v9-2"></span>' in html and ">9 (2)<" in html


def test_dual_verse_without_sanskrit_has_no_sanskrit_column():
    html = build.verse_html(verse(hk="", hk_te="b", dual=True), e_for("v9.tel"))
    assert "dual no-sa" in html and "col-sa" not in html and "col-te" in html


def test_dual_off_shows_only_the_sanskrit():
    html = build.verse_html(verse(hk="a", hk_te="b"), e_for("v9"))
    assert "dual" not in html and "col-te" not in html


def test_telugu_verse_is_tagged_and_plain_verse_is_not():
    tagged = build.verse_html(verse(hk="a", lang="te"), e_for("v9"))
    assert "te-verse" in tagged and "lang-tag" in tagged
    plain = build.verse_html(verse(hk="a"), e_for("v9"))
    assert "te-verse" not in plain and "lang-tag" not in plain


def test_telugu_text_is_the_same_in_both_modes_and_the_dual_text_only_in_telugu_script():
    d = doc()
    store.find(d, "v1")["lang"] = "te"
    store.merge_dual(d, "v1")
    pairs, te = build.hk_entries(d), build.telugu_ids(d)
    assert te == {"v1", "v1.tel"}
    telugu = render.script("telugu")
    out = build.render_script(pairs, te, telugu)
    assert out["zuddha"]["e"]["v1.tel"] == out["saraLa"]["e"]["v1.tel"]
    assert "ఙ" not in "".join(out["zuddha"]["e"]["v1.tel"])
    deva = build.render_script(pairs, te, render.script("devanagari"))
    assert "v1.tel" not in deva["saraLa"]["e"] and "v1" in deva["zuddha"]["e"]
