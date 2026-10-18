"""Company settings: the MISV values the BG415A export needs (ARCHITECTURE.md §11).

Read by everyone in the company, changed by an admin. Stored as JSON on the company row;
a missing value stays missing (the export lists it as a gap), never a placeholder.
"""

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.db.tables import Company


class CompanySettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    sender: str | None = Field(default=None, max_length=35)
    sender_code: str | None = Field(default=None, max_length=35)
    recipient: str | None = Field(default=None, max_length=35)
    recipient_code: str | None = Field(default=None, max_length=35)
    lodging_office: str | None = Field(default=None, min_length=8, max_length=8)
    declarant_eori: str | None = Field(default=None, max_length=17)


class NotAdminError(PermissionError):
    pass


async def company_settings(db: AsyncSession, company_id: str) -> CompanySettings:
    stored = await db.scalar(select(Company.export_settings).where(Company.id == company_id))
    return CompanySettings.model_validate(stored or {})


async def save_company_settings(
    db: AsyncSession, *, company_id: str, role: str, settings: CompanySettings
) -> CompanySettings:
    if role != "admin":
        raise NotAdminError("company settings are changed by an admin")
    company = await db.get(Company, company_id)
    if company is None:
        raise LookupError(company_id)
    company.export_settings = settings.model_dump(mode="json", exclude_none=True)
    await db.commit()
    return settings
