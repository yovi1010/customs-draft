"""Excel export (ARCHITECTURE.md §5.3): one sheet per summary table, always available."""

import io

from openpyxl import Workbook
from openpyxl.styles import Font

from docuai.export.summary import ExportSummary


def write_excel(summary: ExportSummary) -> bytes:
    workbook = Workbook()
    first = workbook.active
    if first is not None:
        workbook.remove(first)
    for table in summary.tables:
        sheet = workbook.create_sheet(title=table.title[:31])  # Excel's sheet-name limit
        sheet.append(list(table.columns))
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for row in table.rows:
            sheet.append(list(row))  # numbers stay numbers (Decimal), never text
        for column in sheet.columns:
            width = max((len(str(c.value)) for c in column if c.value is not None), default=8)
            letter = column[0].column_letter
            sheet.column_dimensions[letter].width = min(width + 2, 60)
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()
