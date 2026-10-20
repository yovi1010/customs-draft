"""Decoding a published TARIC chapter tree (a script of array literals, never run)."""

import pytest

from docuai.reference.nomenclature import NomenclatureFormatError, chapter_tree

# Shaped like the published files: grouping heading (suffix 10), code lines (80), footnotes.
SCRIPT = (
    'footnotes = [["1","TN","701","Prohibited.",0,null]];\n'
    'chaptertree = [["false","0","3900000000","80","0","PLASTICS : ","false",null,'
    '[["1","TN","701","Prohibited.",null]],'
    '[["false","1","3901000000","10","0","I. PRIMARY FORMS : ",null,"false",null,'
    '[["false","2","3901000000","80","0","Polymers of ethylene : ","false",null,'
    '[["false","3","3901200000","80","1","Polyethylene having a specific gravity of 0,94'
    '\u00a0or more","false",null,'
    '[["false","4","3901201000","80","2","In the forms mentioned in note 6<br>(b)",'
    'null,null,"false",null,null,null,null],'
    '["false","4","3901209000","80","2","Other\t",null,null,"true",null,null,null,null]]'
    "]]]]]]]];\n"
)


def test_code_lines_are_read_with_their_text_and_leaves() -> None:
    tree = chapter_tree(SCRIPT, "39", "2024-04-22")
    assert [(line.code, line.leaf) for line in tree.lines] == [
        ("3900000000", False),
        ("3901000000", False),
        ("3901200000", False),
        ("3901201000", True),
        ("3901209000", True),
    ]
    assert [c.code for c in tree.declarable_under("390120")] == ["3901201000", "3901209000"]
    found = tree.find("3901201000")
    assert found is not None
    assert found.description == "In the forms mentioned in note 6 (b)"
    other = tree.find("3901209000")
    assert other is not None
    assert (other.description, other.declarable) == ("Other", True)
    polymers = tree.find("3901000000")
    assert polymers is not None
    assert polymers.description == "Polymers of ethylene"


def test_grouping_headings_are_not_code_lines() -> None:
    tree = chapter_tree(SCRIPT, "39", "2024-04-22")
    assert all(line.description != "I. PRIMARY FORMS" for line in tree.lines)


def test_a_taric_grouping_heading_prefixes_the_codes_under_it() -> None:
    script = (
        'chaptertree = [["false","2","3802900000","80","1","Other : ",null,'
        '[["false","3","3802900011","10","2","Soda flux calcinated diatomaceous earth : ",'
        'null,[["false","4","3802900011","80","3","Acid washed",null,null,"false"],'
        '["false","4","3802900019","80","3","Other",null,null,"true"]],"false"],'
        '["false","3","3802900090","80","2","Other",null,null,"true"]]]];'
    )
    tree = chapter_tree(script, "38", "2024-12-04")
    assert [(c.code, c.description) for c in tree.declarable_under("38029000")] == [
        ("3802900011", "Soda flux calcinated diatomaceous earth: Acid washed"),
        ("3802900019", "Soda flux calcinated diatomaceous earth: Other"),
        ("3802900090", "Other"),
    ]


@pytest.mark.parametrize("script", ["", "chaptertree = [];", "chaptertree = alert(1);"])
def test_anything_else_is_a_format_error(script: str) -> None:
    with pytest.raises(NomenclatureFormatError):
        chapter_tree(script, "39", "2024-04-22")
