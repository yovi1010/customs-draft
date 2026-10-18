import json
from pathlib import Path

from tools.hs_import import cn_passages, hierarchy_passages

HIERARCHY = [
    {"roman_id": "XIII", "title": "ARTICLES OF STONE", "legal_notes": "", "chapters": []},
    {"roman_id": "XIII", "title": "ARTICLES OF STONE", "legal_notes": "Section note 1.",
     "explanatory_notes": "", "chapters": [
        {"number": "68", "title": "Stone", "legal_notes": "Chapter note.", "headings": []},
        {"number": "68", "title": "Stone", "legal_notes": "", "explanatory_notes": "General.",
         "headings": [{"code": "6806", "description": "Mineral wools", "explanatory_notes":
                       "Short.", "subheadings": [{"code": "6806.20", "description": "- Exfoliated",
                                                  "content": "Subheading note."}]},
                      {"code": "6806", "description": "Mineral wools",
                       "explanatory_notes": "The longer heading note wins."}]},
    ]},
]  # fmt: skip


def test_overlapping_records_are_merged_and_the_fullest_text_wins(tmp_path: Path) -> None:
    path = tmp_path / "customs_hierarchy.json"
    path.write_text(json.dumps(HIERARCHY), "utf-8")
    found = {p.reference: p for p in hierarchy_passages(path)}
    assert set(found) == {
        "Section XIII notes", "Chapter 68 notes", "WCO EN Chapter 68", "WCO EN 68.06",
        "WCO EN subheading 6806.20",
    }  # fmt: skip
    assert found["Section XIII notes"].codes == ("68",)
    assert found["WCO EN 68.06"].text == "The longer heading note wins."
    assert found["WCO EN subheading 6806.20"].codes == ("680620",)
    assert {p.source for p in found.values()} == {"legal_note", "wco_note"}


def test_cn_notes_skip_titles_and_keep_the_codes(tmp_path: Path) -> None:
    path = tmp_path / "cn.json"
    notes = {
        "2019": [{"codes": "2019", "note": "Explanatory notes to the Combined Nomenclature"}],
        "680620": [{"codes": "68062010 and 68062090", "note": "Perlite, a filter aid."}],
    }
    path.write_text(json.dumps(notes), "utf-8")
    (only,) = cn_passages(path)
    assert (only.reference, only.codes) == ("CN EN 68062010 and 68062090", ("680620",))
