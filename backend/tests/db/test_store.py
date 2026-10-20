"""Packet store against Postgres: what is saved projects to the same draft (`poe test-db`)."""

from builders import choose, obs, set_value
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import create_company_with_admin
from docuai.checks.catalogue import load_tolerances
from docuai.db.tables import File
from docuai.draft.documents import DocumentInfo
from docuai.draft.precedence import load_precedence
from docuai.facts.layout import SourceFile
from docuai.jobs.store import (
    StoredDocument,
    add_file,
    append_command,
    create_packet,
    list_packets,
    load_projection_data,
    save_documents,
    save_observations,
)
from docuai.projection.project import ProjectionInputs, project


async def test_saved_facts_and_commands_project_like_in_memory(db: AsyncSession) -> None:
    admin = await create_company_with_admin(db, company_name="A", username="b", password="x" * 12)
    packet_id = await create_packet(
        db, company_id=admin.company_id, user_id=admin.user_id, name="TR-0412"
    )
    file = SourceFile(
        file_id="file-1", sha256="a" * 64, filename="pl.pdf", media_type="application/pdf",
        size=1, storage_key="sha256/aa/" + "a" * 64,
    )  # fmt: skip
    await add_file(db, company_id=admin.company_id, packet_id=packet_id, file=file)
    file_row_id = await db.scalar(select(File.id).where(File.packet_id == packet_id))
    assert file_row_id is not None
    info = DocumentInfo(document_id="pl", doc_type="packing_list", decimal_separator=",")
    await save_documents(
        db,
        company_id=admin.company_id,
        packet_id=packet_id,
        documents=[
            StoredDocument(
                info=info, file_id=file_row_id, first_page=1, last_page=1, status="ready"
            )
        ],
    )
    facts = [obs("pl", "header.gross_mass_kg", "1.226,00"), obs("pl", "header.incoterm", "FCA")]
    await save_observations(
        db, company_id=admin.company_id, packet_id=packet_id, observations=facts
    )
    await save_observations(
        db, company_id=admin.company_id, packet_id=packet_id, observations=facts
    )
    commands = [
        set_value("c1", "header.gross_mass_kg", "1240", before="1226.00").model_copy(
            update={"packet_id": packet_id}
        ),
        choose("c2", "header.incoterm", facts[1].observation_id, before="FCA").model_copy(
            update={"packet_id": packet_id}
        ),
    ]
    for command in commands:
        await append_command(db, company_id=admin.company_id, command=command)
    await db.commit()

    loaded = await load_projection_data(db, admin.company_id, packet_id)
    assert loaded.documents == (info,)
    assert len(loaded.observations) == 2  # saved twice, stored once
    assert [c.command_id for c in loaded.commands] == ["c1", "c2"]  # append order

    def draft(observations, commands):  # type: ignore[no-untyped-def]
        return project(
            ProjectionInputs(
                documents=(info,), observations=tuple(observations), commands=tuple(commands),
                precedence=load_precedence(), tolerances=load_tolerances(),
            )
        )  # fmt: skip

    assert draft(loaded.observations, loaded.commands) == draft(facts, commands)
    assert [p.packet_id for p in await list_packets(db, admin.company_id)] == [packet_id]
    assert await list_packets(db, "cmp-other") == ()


async def test_the_same_files_in_a_second_packet_keep_their_own_facts(db: AsyncSession) -> None:
    """Facts are content-addressed, but per packet: dropping the same documents again (a
    new packet for a re-sent shipment) must not leave the new packet without facts."""
    admin = await create_company_with_admin(db, company_name="A", username="b", password="x" * 12)
    facts = [obs("pl", "header.gross_mass_kg", "1.226,00"), obs("pl", "header.incoterm", "FCA")]
    packets = []
    for name in ("first", "second"):
        packet_id = await create_packet(
            db, company_id=admin.company_id, user_id=admin.user_id, name=name
        )
        await save_observations(
            db, company_id=admin.company_id, packet_id=packet_id, observations=facts
        )
        packets.append(packet_id)
    await db.commit()
    for packet_id in packets:
        loaded = await load_projection_data(db, admin.company_id, packet_id)
        assert sorted(o.field_key for o in loaded.observations) == [
            "header.gross_mass_kg", "header.incoterm"
        ]  # fmt: skip
