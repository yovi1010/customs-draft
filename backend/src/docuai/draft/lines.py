"""Projection step 3: goods lines from driver rows.

One goods line per row of the first driver document type present (normally the
commercial invoice). ``line_key`` is the source row id, which depends only on
source coordinates, so re-extraction keeps line keys and the edits on them.
Rows of other documents are matched to these lines in draft/matching.py.
"""

from collections.abc import Sequence

from docuai.draft.slots import RowSlots, Slots


def driver_rows(slots: Slots, line_drivers: Sequence[str]) -> tuple[RowSlots, ...]:
    for doc_type in line_drivers:
        rows = tuple(row for row in slots.rows if row.doc_type == doc_type)
        if rows:
            return rows
    return ()
