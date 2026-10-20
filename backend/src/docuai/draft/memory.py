"""Company memory (ARCHITECTURE.md §10.1, M4): what a company's users decided before.

The first kind it holds is package kinds. A supplier's own package code ("SS6" for a
super sack) has no global mapping, by design: the user picks the kind once, and the
company's memory remembers the printed term. On later packets a document printing the
same term gets the remembered code as a candidate, chosen by ``company_memory`` and
always shown for checking. Terms are compared folded (case and spacing), never fuzzily.

Memory is data the jobs layer loads per company and passes to ``project()``; this module
only reads it and works out what a user's command teaches it. It never does I/O.
"""

from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict

from docuai.core.units import UnitFamily, canonical_unit, unit_family
from docuai.draft.commands import Command, SetValue
from docuai.draft.model import ActiveDocument
from docuai.draft.paths import HeaderPath
from docuai.facts.observations import Observation

PACKAGE_KIND_KEY = "header.packages_kind"


class RememberedTerm(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    printed: str  # folded: casefold, single spaces
    code: str  # e.g. a Rec. 21 package kind code


class CompanyMemory(BaseModel):
    """A company's remembered terms; for one term the last remembered code wins."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    package_kinds: tuple[RememberedTerm, ...] = ()

    def package_kind(self, printed: str) -> str | None:
        folded = fold_term(printed)
        found = None
        for term in self.package_kinds:
            if term.printed == folded:
                found = term.code
        return found


def fold_term(printed: str) -> str:
    return " ".join(printed.split()).casefold()


def learned_package_kinds(
    command: Command,
    observations: Iterable[Observation],
    active: Iterable[ActiveDocument],
) -> tuple[RememberedTerm, ...]:
    """The terms a user's package-kind choice teaches: every package kind the packet's
    usable documents print that has no known code is remembered as the chosen code."""
    if not isinstance(command, SetValue) or command.is_system:
        return ()
    path = command.path
    if not isinstance(path, HeaderPath) or str(path) != PACKAGE_KIND_KEY:
        return ()
    code = known_package_kind(command.value)
    if code is None:
        return ()
    usable = {document.document_id for document in active if document.usable}
    terms: dict[str, RememberedTerm] = {}
    for observation in observations:
        if observation.field_key != PACKAGE_KIND_KEY:
            continue
        if observation.source.document_id not in usable:
            continue
        printed = fold_term(observation.raw_value)
        if printed and known_package_kind(printed) is None:
            terms.setdefault(printed, RememberedTerm(printed=printed, code=code))
    return tuple(terms.values())


def known_package_kind(text: str) -> str | None:
    """The package kind code for a term the unit tables know, else None."""
    return canonical_unit(text) if unit_family(text) is UnitFamily.PACKAGES else None
