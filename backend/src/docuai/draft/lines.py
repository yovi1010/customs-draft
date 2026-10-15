"""Projection step 3 (M0 subset): goods lines from driver rows.

One goods line per row of the first driver document type present (normally the
commercial invoice). ``line_key`` is the source row id, which depends only on
source coordinates, so re-extraction keeps line keys and the edits on them.
Matching packing-list and transport rows to driver rows is M2.
"""

from collections.abc import Sequence

from docuai.draft.slots import RowSlots, Slots


def driver_rows(slots: Slots, line_drivers: Sequence[str]) -> tuple[RowSlots, ...]:
    for doc_type in line_drivers:
        rows = tuple(row for row in slots.rows if row.doc_type == doc_type)
        if rows:
            return rows
    return ()
