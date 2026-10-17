from docuai.draft.document_types import load_document_types
from docuai.jobs.pipeline import EXTRACTORS


def test_every_extractor_the_registry_names_is_wired() -> None:
    named = {t.extractor for t in load_document_types().types.values() if t.extractor}
    assert named <= set(EXTRACTORS), sorted(named - set(EXTRACTORS))
