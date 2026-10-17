"""The expected draft of a synthetic packet, derived from its spec (the ground truth).

The documents follow the shipment except where a document overrides what it prints; the
expected value is then the one precedence picks (ARCHITECTURE.md §9.2): packing list >
CMR > invoice for masses and packages, proof of origin > invoice for origin.
"""

from decimal import Decimal

from docuai.core.countries import country_code
from docuai.core.incoterms import incoterm_code
from docuai.draft.derived import allocate
from tools.corpus_score import (
    ExpectedDocument,
    ExpectedFindings,
    ExpectedLine,
    ExpectedPacket,
    LineMatch,
)
from tools.synth.spec import Document, PacketSpec

DEFAULT_MUST_NOT = ("MASS-02", "VAL-01", "VAL-02", "DOC-03")


def _first(spec: PacketSpec, *types: str) -> Document | None:
    return next((d for t in types for d in spec.documents if d.type == t), None)


def _plain(value: Decimal) -> str:
    return format(value.normalize(), "f") if value == value.to_integral_value() else str(value)


def expected(spec: PacketSpec) -> ExpectedPacket:
    lines = spec.lines
    amounts = [line.amount for line in lines]
    shares = allocate(spec.credit, amounts) if spec.credit else [Decimal(0)] * len(lines)
    invoice = _first(spec, "commercial_invoice")
    total = (invoice.overrides.total if invoice else None) or sum(amounts, Decimal(0)) - (
        spec.credit or 0
    )
    mass_doc = _first(spec, "packing_list", "cmr", "commercial_invoice")
    gross = (mass_doc.overrides.gross_kg if mass_doc else None) or sum(
        (line.gross_kg for line in lines), Decimal(0)
    )
    packages = (mass_doc.overrides.packages if mass_doc else None) or sum(
        line.packages for line in lines
    )
    proof = _first(spec, "certificate_of_origin")
    proof_origin = country_code(proof.overrides.origin or lines[0].origin) if proof else None
    has_packing_list = _first(spec, "packing_list") is not None

    header: dict[str, str] = {
        "declaration_type": "IM",
        "additional_declaration_type": "A",
        "invoice_currency": spec.currency,
        "invoice_total": f"{total:.2f}",
        "incoterm": incoterm_code(spec.incoterm) or spec.incoterm,
        "incoterm_place": spec.incoterm_place,
        "gross_mass_kg": _plain(gross),
        "packages_count": str(packages),
        "packages_kind": spec.package_code,
    }
    if _first(spec, "cmr") is not None:
        header["country_of_dispatch"] = spec.dispatch_country
    expected_lines = []
    for line, share in zip(lines, shares, strict=True):
        fields: dict[str, str | None] = {
            "quantity": _plain(line.quantity),
            "unit": spec.unit_code,
            "amount": f"{line.amount - share:.2f}",
            "origin": proof_origin or country_code(line.origin),
        }
        if has_packing_list:
            fields |= {
                "net_mass_kg": _plain(line.net_kg),
                "gross_mass_kg": _plain(line.gross_kg),
                "packages_count": str(line.packages),
            }
        match = LineMatch(description_contains=line.description)
        expected_lines.append(ExpectedLine(match=match, **fields))
    must_not = tuple(r for r in DEFAULT_MUST_NOT if r not in spec.findings.must)
    return ExpectedPacket(
        packet=spec.packet,
        status="verified",
        split="development",
        declaration_date=spec.declaration_date,
        documents=[
            ExpectedDocument(file=d.file, pages=str(_page(spec, d)), type=d.type)
            for d in spec.documents
        ],
        header=header,
        lines=expected_lines,
        findings=ExpectedFindings(
            must=list(spec.findings.must),
            must_not=sorted({*must_not, *spec.findings.must_not}),
        ),
        ignore=[
            "header.exporter_name", "header.importer_name", "header.importer_eori",
            "header.declarant_eori",
        ],
    )  # fmt: skip


def _page(spec: PacketSpec, document: Document) -> int:
    """A document's page in its file: documents sharing a file are its pages, in order."""
    same_file = [d for d in spec.documents if d.file == document.file]
    return same_file.index(document) + 1
