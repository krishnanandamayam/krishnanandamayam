"""The boxed header a verse may carry under ``box:``."""

from tools import build

VERSE = {
    "type": "verse",
    "id": "v1",
    "title": "nirmalatvam",
    "hk": "vande",
    "box": {
        "en": "PURITY <TRUTH>",
        "note": {"hk": "nijam", "en": "TRUTH"},
        "terms": [{"hk": "nirbhayatvam", "en": "Fearlessness"}],
    },
}
RENDERED = {
    "v1": ["VERSE"],
    "v1.title": ["TITLE"],
    "v1.box.note": ["NOTE"],
    "v1.box.0": ["TERM"],
}


def test_box_words_follow_the_script_switch():
    assert build.box_hk(VERSE) == [("v1.box.note", "nijam"), ("v1.box.0", "nirbhayatvam")]


def test_box_is_above_the_verse_with_the_title_inside():
    out = build.verse_html(VERSE, RENDERED)
    order = ['class="boxed"', "TITLE", "PURITY &lt;TRUTH&gt;", "NOTE", "(TRUTH)", 'class="terms"', "TERM",
             "Fearlessness", "VERSE"]  # fmt: skip
    positions = [out.index(s) for s in order]
    assert positions == sorted(positions)


def test_a_verse_without_a_box_has_none():
    assert "boxed" not in build.verse_html({"id": "v1", "hk": "vande"}, RENDERED)
