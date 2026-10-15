"""Packet store against Postgres: what is saved projects to the same draft (`poe test-db`)."""

from builders import choose, obs, set_value
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import create_company_with_admin
from docuai.checks.catalogue import load_tolerances
from docuai.draft.documents import DocumentInfo
from docuai.draft.precedence import load_precedence
from docuai.jobs.store import (
    StoredDocument,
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
    info = DocumentInfo(document_id="pl", doc_type="packing_list", decimal_separator=",")
    await save_documents(
        db,
        company_id=admin.company_id,
        packet_id=packet_id,
        documents=[
            StoredDocument(info=info, file_id="f", first_page=1, last_page=1, status="ready")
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
