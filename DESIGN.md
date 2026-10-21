# DocuAI: design system

Status: draft for review · 2026-10-15

This is how the app looks, reads and behaves. Read it before you build or change any UI.

- The **values** live in `frontend/src/styles/tokens.css`. This document names the tokens and says when to use them.
- If this document and the CSS disagree, fix one of them in the same change.
- Origin: the old `customs_automation/DESIGN.md` palette and the Draft screen (summary tiles, value chips with provenance, grouped TARIC codes), turned into real tokens with one meaning per colour.

---

## 1. Principles

1. **Calm screen for an expert.** The UI is dense, aligned and quiet. Users process many packets a day, so efficiency beats friendliness.
2. **Colour means something, or it isn't there.** Neutral slate everywhere. Colour is for status and the one primary action. If everything is amber, nothing is.
3. **Every value shows where it came from.** A provenance line ("from invoice p2", "suggestion · 82%", "edited by you") goes under every value that matters. It says something new or it moves: in the goods table, the source most of a column comes from is named once, in the column header (§5).
4. **One thing selected, one place to look.** Selecting a field, finding or document shows it in the inspector. The core flow has two pop-ups only (decided 2026-10-20): entering a value opens the ValueEditor in a Popover (on a finding card, or on a value in the Review XML view), and a document page can be read large in the DocumentDialog. Everything else stays in the panes.
5. **Never move content under the user.** Live updates fill in around the user. They never change the field the user is editing, and they never shift the row under the cursor.
6. **Keyboard first, mouse friendly.** Everything a broker repeats can be done without the mouse.

## 2. How coherence is enforced

A document alone doesn't keep a UI consistent. These do:

- **Tokens only.** Raw colours, sizes and shadows exist only in `tokens.css`.
  - Stylelint rejects hex/rgb values and `!important` everywhere else.
  - ESLint rejects the `style` prop.
- **Semantic names in components.** Components use semantic tokens (`--color-border`), never primitives (`--slate-200`). Primitives are visible only inside `tokens.css`. That way dark mode or a rebrand later is a token swap.
- **Shared components.** Screens are composed only from components in `frontend/src/ui/`. A new visual pattern means three things in the same change:
  - a new component;
  - an entry on the `/design` page;
  - a section here.
- **The `/design` page.** It is a route in the app showing every component in every state, in both languages. Playwright screenshots it in bg and en (`uv run poe web-e2e`, part of the gates), so visual drift fails the build.
  - Baselines live in `frontend/e2e/__screenshots__/`, one set per platform (rendering differs between operating systems; a Linux CI needs its own set).
  - Update them only for an intended design change: `npm run e2e -- --update-snapshots`, then look at the new images before committing.
  - The colour tolerance is tight (0.05) on purpose: a darker shade of the action blue must fail.
- **One formatter.** Numbers, money, mass, dates and codes are formatted only through `frontend/src/format.ts` (§7). No `toFixed` and no string concatenation in components.

## 3. Tokens

### 3.1 Colour: neutrals and action

| Token | Value | Use |
|---|---|---|
| `--color-chrome` | `#1E293B` | top navigation bar only |
| `--color-canvas` | `#F8FAFC` | app background, table header, tile strip |
| `--color-surface` | `#FFFFFF` | panes, cards, inputs |
| `--color-surface-hover` | `#F1F5F9` | row and control hover, ghost input hover |
| `--color-border` | `#E2E8F0` | 1px hairlines, the main divider |
| `--color-border-strong` | `#CBD5E1` | pane separators, input borders when shown |
| `--color-ink` | `#0F172A` | titles, keys, values that must be read first |
| `--color-body` | `#334155` | body text, cell values |
| `--color-muted` | `#64748B` | labels, provenance lines, metadata |
| `--color-action` | `#2563EB` | the primary button, links, active tab, focus ring |
| `--color-action-hover` | `#1D4ED8` | hover on action elements |
| `--color-action-subtle` | `#EFF6FF` | selected row, chip or finding |
| `--color-action-border` | `#93C5FD` | hover border on selectable items |

### 3.2 Colour: status

Each colour has one meaning.

| Token set | Values (fg / bg / bar) | Meaning | Used for |
|---|---|---|---|
| `--status-attention-*` | `#92400E` / `#FFFBEB` / `#D97706` | **needs your input** | decision and missing fields, decision findings |
| `--status-check-*` | `#92400E` / — / `#D97706` (ring only) | **worth a glance** | low-confidence values, machine suggestions |
| `--status-edited-*` | `#1D4ED8` / — / — | **your value** | fields set by a user command |
| `--status-error-*` | `#991B1B` / `#FEE2E2` / `#DC2626` | **broken or blocking** | the 3 blockers, unreadable documents, XML invalid |
| `--status-ok-*` | `#166534` / `#DCFCE7` / — | **done** | "Saved", export complete. Use sparingly. |
| `--color-evidence-*` | stroke `#CA8A04`, fill `rgba(250,204,21,.30)` | **"it's here"** | polygon highlight on the document page only |

Confident, automatic values have **no status colour**. That is intentional: quiet is the normal state.

### 3.3 Typography
- **Sans:** `Inter` (self-hosted, variable), falling back to `Segoe UI, Roboto, sans-serif`. **Mono:** `JetBrains Mono`, falling back to `SF Mono, monospace`.
- **Tabular numbers:** `font-variant-numeric: tabular-nums` on every number.
- **Mono is for codes only:** TARIC/CN codes, EORI, LRN and document numbers.

| Token | Size / line height | Weight | Use |
|---|---|---|---|
| `--text-xs` | 11 / 16 | 500 | chip provenance line, badges |
| `--text-sm` | 12 / 16 | 500 | labels (tiles: uppercase, tracking .04em), table header (600), metadata |
| `--text-base` | 14 / 20 | 400 | body, cells, inputs |
| `--text-md` | 16 / 24 | 600 | section and pane headers |
| `--text-cell` | 16 / 22 | 500 | goods table values (the description in 600): the centre of the declaration, read first |
| `--text-lg` | 20 / 28 | 600 | inspector title |
| `--text-xl` | 24 / 32 | 700 | page title (Inbox only, since the workspace uses the packet bar) |

### 3.4 Spacing, radius, elevation, motion
- **Spacing.** A 4px base with an 8px rhythm: `--space-1` 4, `-2` 8, `-3` 12, `-4` 16, `-6` 24, `-8` 32, `-12` 48. Use 4 and 12 only inside dense components (cells, chips).
- **Radius.** `--radius-control` 6 (buttons, inputs, chips), `--radius-card` 8 (cards, panes), `--radius-pill` 999 (badges, counts). Nothing larger.
- **Pane sizes.** `--size-attention` 300, `--size-rail` 56 (the attention pane folded), `--size-inspector` 440.
- **Elevation.**
  - `--shadow-card` is `0 1px 2px rgba(15,23,42,.05)`.
  - `--shadow-overlay` is `0 10px 15px -3px rgba(15,23,42,.10)`, for menus, popovers and the export dialog only.
  - Panes are separated by borders, not shadows.
- **Motion.** `--duration-fast` 120ms (hover, focus), `--duration-base` 200ms (pane and inspector transitions). Live-filled values flash `--color-action-subtle` once, for 600ms. Under `prefers-reduced-motion`, everything is instant.

## 4. Field and finding status

This is the most important table in the document. Every screen uses the same mapping.

| Field status | Dot | Left bar | Provenance line (examples) |
|---|---|---|---|
| auto | none | none | `from invoice p1` · `from packing list` · `Σ of lines` |
| check | amber ring | none | `suggested code · check it` · `remembered · check it` · `low confidence` |
| decision | amber filled | amber 3px, on `--status-attention-bg` | `2 sources disagree` |
| missing | amber filled | amber 3px, on `--status-attention-bg` | `Missing · required for XML` |
| missing on every line | amber filled | none: the column header says it once ("● 5 missing", attention colours) | none (on hover) |
| edited | blue filled | none | `edited by you` |
| stale edit | blue ring | amber 3px | `edited by you · document now reads 12` |

| Finding severity | Where | Visual |
|---|---|---|
| blocker | banner at the top of the workspace (packet-level, rare) | error colours, icon, one action |
| decision | attention queue | card with amber left bar |
| check | attention queue | card, amber ring icon, no bar |
| info | attention queue (collapsed group "n notes") | muted card |

**Rules**
- **Colour is never the only signal.** Every dot has text: the provenance line, or a label for screen readers.
- **One amber surface per place, not one per cell.** When a field is missing on every line (two or more), the goods-table header carries the attention state and its cells keep only the dot (`flaggedInHeader`). SummaryTiles show the amber bar without the amber fill.
- **The amber bar always means "needs your input"**, nothing else. The old app used a similar amber bar for "edited". Don't repeat that.
- **The primary button and the action blue** are for actions. The edited dot is the only non-action use of blue, and it is small.

## 5. Layout

- **Desktop first.** The minimum supported width is 1280px; the design targets 1440–1920. Many brokers use two monitors, and the inspector can be popped out later (M4).
- **App shell:** a top bar (48px, `--color-chrome`), then content.
- **Inbox:** one column, max width 1200px. The whole window is the drop target: dragging files in shows a full-window overlay, "Drop to create a packet".
- **Workspace:** a CSS grid, with each pane scrolling on its own. The page itself never scrolls.
  ```
  [ packet bar 48px: name · Documents (n) ▾ · status counts · Export ]
  nothing selected:  [ attention 300px | draft minmax(0,1fr) ]
  a value selected:  [ rail 56px      | draft minmax(0,1fr) | inspector 440px ]
  a finding selected: [ attention 300px | draft minmax(0,1fr) | inspector 440px ]
  [ footer 40px: "Unsigned local draft · not a filing" · Saving… / Saved ]
  ```
  - **The inspector opens on demand.** It appears when something is selected that points at a field, and closes with its × button or `Esc` (which clears the selection). With nothing selected, the draft takes its width: on a 15–16" laptop (about 1536px wide at 125% scaling) a permanently empty inspector cost a quarter of the screen and pushed the goods table into sideways scrolling.
  - **A selected value folds the attention pane** into the AttentionRail, so the goods table keeps its width next to the inspector. A selected finding keeps the pane open, since the user is working in it. The rail's button opens the pane again for that selection; selecting another value folds it again.
  - Below 1280px, the inspector becomes a drawer over the draft.
  - Dropping files on the workspace adds them to the current packet.
- **Review XML view** (decided 2026-10-21). The whole BG415A declaration as the file will say it, value by value. It is a view of the workspace, not a dialog: it takes the draft pane's place, opened with "Review XML" in the Export dialog (which closes) and left with "Back to the draft". The attention pane and the inspector work as in the draft, so selecting a value shows its sources and document evidence in the inspector, and no pop-up is stacked on a dialog (§1.4).
  - Top: the title, a muted line ("What the BG415A file will contain, value by value"), "Back to the draft" (ghost) and the XML download (secondary, labelled as in the Export dialog; the packet bar's Export stays the view's one primary). When values are missing, the Export dialog's amber Banner under it.
  - Then one XmlSection per part of the file: Message, Declaration, Parties, Shipment, then one per XML goods item.
  - **A goods item groups lines** (same code and origin, ARCHITECTURE.md §11). Its heading says so ("XML goods item 2 · 3 invoice lines · 8481 80 81 90"); under it, the item's own and combined values (totals, statistical value, procedure), calculated and read-only; then each invoice line on its own, nested, with the same fields every time (description, commodity code, gross and net mass, supplementary units, value, origin, packages), each with its source. Edits always go to one line, never to a combined value. For an item of one line, the combined values that repeat the line are left out.
  - Who can change what: a draft field is edited with a `SetValue` command (the XML is never edited directly); a company setting (admins) and the LRN are edited in place; template, calculated and generated values are read-only and their provenance line says why ("declaration template · fixed", "calculated from 3 lines · edit the lines", "generated when the file is written").
  - Amber means the XML needs the value (missing or in the wrong format). A draft field that is empty but optional for the XML is quiet: "not in the XML · optional".
- **Draft pane, top to bottom:**
  1. Tile strip: Shipment · Parties · Values · Packages and mass · Customs office.
  2. Goods: a title with the line count ("Goods · 3 lines"), the hint "Select any value to see where it comes from" while the inspector is closed, then the goods table.
  3. Nothing else; source comparison lives in the inspector.
- **Goods table:**
  - Columns: Line | Description | Packages | Net (kg) | Gross (kg) | TARIC | Origin | Value | Duty (est.).
  - Numeric columns are right-aligned: the header and the ValueChip text (`align="end"`, value and provenance both). The header is sticky.
  - **The description is a wide column** (about a third of the width, at least 14rem) whose text wraps, at most three lines, in 600; the full text is in the inspector. Every other column stays on one line, so nothing needs sideways scrolling at 1536px with the inspector closed or with the rail.
  - **Cell text is `--text-cell` (16px).** The goods line is the centre of the declaration and is read first; 14px was too small on a laptop. Cells align to the top, so a wrapped description reads across its row.
  - Header labels wrap rather than clip (bottom-aligned), so a long label such as "Мито (прогноза)" stays readable.
  - Row height is at least 48px (two-line chips), taller when a description wraps. Compact mode is 36px, with the provenance line shown on hover.
  - Horizontal scroll happens inside the table only.
  - **Usual source in the header.** When one document type supplies more than half of a column's automatic values (at least two), the header names it under the label ("from packing list", muted `--text-xs`). Automatic cells from that document drop their provenance line; it stays on hover (`title`) and in the inspector. Every other cell keeps its line: another document, a suggestion, an edit, or anything that needs input. (`usualSource` in `workspace/fields.ts`.)

## 6. Components

All components live in `frontend/src/ui/`. Each one appears on `/design` in every state listed here.

- **Button.**
  - Variants: `primary` (one per view; in the workspace it's Export, in a Popover or Dialog its own confirming action), `secondary`, `ghost`, `danger-ghost`.
  - Heights: 28px (sm), 32px (md).
  - Icon-only buttons must have an `aria-label`. Icons come from `lucide-react`; don't mix in another icon set.
- **Ghost input** (cell and inspector editing).
  - It looks like plain text until hover (`--color-surface-hover`) or focus (white, with a 2px focus ring).
  - **Saves on blur or Enter. Esc reverts.** It has no Save button (the ValueEditor, a form in a Popover, does).
  - An invalid value shows a red ring, and the message appears in the inspector.
- **TextField.** A labelled form input, for forms such as login and, later, settings. In-place editing in the draft uses the ghost input instead.
  - The label sits above the input. Height 32px, `--color-border-strong` border, a 2px focus ring.
  - States: default, hover, focus, invalid (error border plus the message under the field, announced with `role="alert"`), disabled.
- **TopBar.** The 48px app bar on `--color-chrome`: the product name on the left, and on the right the language switch and sign-out as ghost buttons in `--color-on-chrome`.
- **ValueChip.** The core pattern, two lines:
  - top line: the value (mono for codes, tabular numbers);
  - bottom line: provenance (`--text-xs`, muted);
  - a status dot on the left.

  Clicking it selects the field. States: default, hover, selected, attention, check, edited, loading (skeleton), stale, read-only.
  **Read-only** (`readOnly`): a value nobody can select or change here (a template, calculated or generated value in the Review XML view). It is plain text, not a button: no hover and no pointer.
  In a numeric table column the text is right-aligned (`align="end"`); the dot stays on the left.
  In the goods table it is `size="lg"` (`--text-cell`); the description chip also has `wrap`: the value wraps, at most three lines, in 600.
- **StatusDot.** 8px. Variants as in §4. Always paired with text.
- **SummaryTile.**
  - Content: an uppercase label with "›", a value line (`--text-base`, 600, ellipsis), and a sub-line (`--text-sm`, muted).
  - The attention variant adds the amber bar, with no amber fill: at tile size the bar is enough, and five amber tiles would drown the one that matters.
  - Clicking it opens the header group in the inspector.
  - Loading (documents still being read, nothing known yet): two skeleton lines instead of the value and sub-line, no amber bar.
- **DocumentChip.**
  - Content: a document-type icon, the type label and the page range, with a dropdown to change the type.
  - States: processing (inline spinner), ready, failed (error ring, "couldn't read"), excluded (muted, struck through).
  - Shown in the DocumentList, not in the packet bar (one row per document does not fit there once a packet has more than a few).
- **DocumentList.** The packet's documents, in a wide Popover opened by the packet bar's "Documents (n) ▾" button (secondary, sm).
  - One row per document: its DocumentChip; under it, muted `--text-xs`, the file it was cut from and its role in the draft ("goods lines from here", "earlier purchase · not used"); on the right a secondary "Open" button with an eye icon, which shows the document in the DocumentDialog.
  - Rows are separated by `--color-border` hairlines; the list scrolls inside the Popover.
- **FileProgress.** While a packet is being read, under the info banner: a summary line (`--text-base`, 600: "3 of 11 files read") and one row per file in a grid of columns at least `--size-card-max` wide: an icon (spinning loader while reading, check in `--status-ok-fg` when read, warning in `--status-error-fg` when unreadable), the file name (ellipsis) and a muted note ("reading…"). The spinner stops under `prefers-reduced-motion`. It disappears when reading is done.
- **FindingCard.**
  - A severity icon.
  - A title: one line, at most 8 words.
  - A body: what each source says, and which value the draft used and why. At most two lines; a longer body is cut with a "More" link (`--text-sm`, action colour) that opens it in place.
  - **Sources.** When the finding's field has two or more different values, the card lists them instead of the body: one row per document, its type label muted on the left, the value formatted through `format.ts` on the right (600, tabular). The body moves under "More". Disagreements are never written as `packing_list: 3570` in prose.
  - **No internal names.** A `field` parameter is shown as the field's label ("Invoice total"), never its key.
  - Up to 3 actions, the first being the recommended one. Every action is a `secondary` sm button, so none reads as plain text; the recommended one has the action colour (text and `--color-action-border`). They share a row when they fit and wrap when they don't.
  - "Enter value" opens the ValueEditor in a Popover stretched to the card's width, under its actions; the field is selected in the inspector at the same time, so its sources stay visible.
  - States: default, selected, resolved (collapses to one line with "Undo").
  - Keyboard focus (Tab, or `J`/`K` in the queue) rings the whole card with the focus ring, not just its header. On the focused card, `Enter` keeps the draft's value (§9).
- **PreparationSummary.** "How this draft was prepared" (ARCHITECTURE.md §5.6), the first thing in the attention pane; the PDF export prints the same content on page 1.
  - A native `<details>` on `--color-canvas` with a border, collapsed by default: a chevron, the title (`--text-sm`, 600) and one muted line ("3 documents · 2 fields missing").
  - Expanded: labelled groups (uppercase `--text-xs` muted titles), each a list of label and value rows: documents (type, how it was read as a muted note, pages), field counts (from documents, derived by rules, suggested, edited, missing), open decisions and checks, reference data (TARIC date, exchange rate with its source and date), versions (models per stage, extractor versions).
  - Values are right-aligned with tabular numbers and formatted through `format.ts`. A group with no rows is left out.
- **ShortcutList.** The keyboard shortcuts of a pane (§9), opened with `?` or the keyboard icon button next to the attention title (its tooltip says "Press ? for keyboard shortcuts").
  - A surface card with `--shadow-card`: a title, a close button (×), then one row per shortcut: keys on the left as `Kbd` chips, what they do on the right (`--text-sm`).
  - **Kbd:** one key, mono `--text-xs` on `--color-canvas`, with a `--color-border-strong` border that is thicker at the bottom. The inspector shows `1`–`3` as Kbd chips next to the first three candidates, so the shortcut is visible where it acts.
  - Not a modal: it sits in the pane and does not trap focus; `Esc` or `?` closes it.
- **GoodsTable.** The draft's goods table (§5): a sticky header on `--color-canvas`, cells holding ValueChips, numeric columns right-aligned, one `wide` column (the description) that wraps, `--text-cell` text, rows at least 48px. It scrolls inside its own border; an empty table shows one muted line ("No goods lines yet"), or, while documents are being read, three rows of skeleton blocks.
- **AttentionRail.** The attention pane folded while the inspector shows a value (§5): `--size-rail` wide, a bordered button with the severity dot (filled when a decision is open, a ring for checks only) and the open count, then the pane's title set vertically (uppercase `--text-xs`, muted). The button opens the pane; its accessible name says so ("Show the attention pane"). States: checks only, a decision open, hover.
- **ListRow.** One row in a list of things to open (the Inbox's packets): title, muted metadata (date), and a status label. "Needs attention" uses the attention colours as a pill; other statuses are muted text. The whole row is one link.
- **Inspector.** Shown only while something is selected (§5). Top to bottom:
  1. a header (field label, EUCDM DE number in muted text, status) with a ghost × button on the right ("Close (Esc)");
  2. the value editor;
  3. candidates, one row per source (document chip, value, "Use this");
  4. the rule explanation;
  5. for a line's item price, the ValueLedger; for the Values tile's fields (invoice total and currency), the VAT base ValueLedger and, when the packet has service invoices, a second ValueLedger of their service lines; for a line's commodity code with HS suggestions, the SuggestionList;
  6. the DocumentViewer.
- **ValueLedger.** The value detail in the inspector, shown when a line's item price is selected: one row per step from the item price, through the customs rate (with its ECB publication date as a muted note) and each addition (with its code), to the customs value (ruled above, bold) and the statistical value, then the indicative duty with its rate and basis ("6.5% · third-country duty"). The goods table's Duty (est.) cell shows the same estimate as a ValueChip; selecting it opens this ledger.
  - **VAT base (estimate).** The same component for the packet: the customs value of all lines, "+" the duty estimate (a muted note when some line has no duty amount), "+" each service cost after entry (its printed description, with why as a muted note), then the VAT base (ruled, bold, with "MISV computes the VAT itself" as its note). The Values tile's second line shows the same total ("VAT base ≈ …").
  - **Service invoices.** One row per service line: the printed description, its amount in EUR, and as the note where it went and why ("in the VAT base · after entry, no Bulgarian VAT charged").
  - Amounts are right-aligned with tabular numbers and formatted through `format.ts` (money with the ISO code after it); additions carry a leading "+".
  - Empty state: one muted line saying why nothing was computed (no customs rate for a currency, or no amount or currency).
- **SuggestionList.** Alternatives for a field in the inspector, best first: today the HS suggestions for a line's commodity code.
  - Each item: the value (mono; codes grouped 4-2-2-2 through `format.ts`), the official description, one or two sentences of reasoning, then muted lines for the cited sources and the number of matching rulings.
  - The one the draft uses is marked "In the draft" on `--color-action-subtle`; every other item has a ghost "Use this" button, which sends an ordinary `SetValue` command.
- **DocumentViewer.**
  - A PDF.js page, fitted to width, with page navigation and zoom (100%, 150%, 200%; the page scrolls inside its frame).
  - The evidence polygon is drawn with `--color-evidence-*` and auto-scrolled into view. Polygons are stored in the page's unrotated space and rotated with the page.
  - When sources disagree, one tab per candidate source (in the inspector, above the viewer).
  - Images use the same overlay.
  - The printed value is shown as text above the page ("Printed: 1.226,00"), and a value without a position says so instead of highlighting nothing silently.
  - In the inspector it has an "Open large" secondary button in its toolbar, and a click on the page (cursor `zoom-in`) does the same: the page opens in the DocumentDialog.
  - **Regions (debug view only).** The viewer can draw many layout lines over the page shown, outlined by OCR confidence: `--color-region-exact` (text layer), `-high` (≥ 0.9), `-medium` (≥ 0.7) and `-low`; the selected one in `--color-region-selected`, thicker. Clicking a region selects it; the same lines are listed next to the viewer as buttons, so the keyboard reaches them too.
- **Banner.** Three kinds, at most one on screen:
  - `info` ("Recalculating…"): `--color-action-subtle`, info icon;
  - `attention` (needs your input, e.g. the Export dialog's incomplete XML): the amber bar on `--status-attention-bg`, `--status-attention-fg` text, a warning triangle; announced as a status, not an alert;
  - `blocker`: the red bar on `--status-error-bg`, announced as an alert.
- **Skeleton.** Static blocks the same size as the final content, in `--color-border`: ValueChips, SummaryTiles and GoodsTable rows while documents are read. No shimmer and no spinners in tables; the FileProgress carries the spinners.
- **Dialog.** Used only for Export, for destructive confirmations (removing a line, excluding a document) and, wide, for the DocumentDialog.
  - A native `<dialog>` shown modally: focus stays inside, Escape and the close button (×, top right) close it, and the page dims behind it (`--color-backdrop`).
  - Surface card, `--radius-card`, `--shadow-overlay`, at most 560px wide; the body scrolls, the title bar stays.
  - Wide: at most `--size-dialog-wide` (1100px) and the window's height less 48px.
- **DocumentDialog.** A document page read large, in the middle of the screen: the wide Dialog titled with the document type and file name, the DocumentViewer filling it (page navigation, zoom, the evidence highlighted when opened from a value). Escape or × closes it.
- **Popover.** A small panel anchored under the element it belongs to: `--color-surface`, `--radius-card`, `--shadow-overlay`, padding 12px; width `--size-card-max`, `--size-popover-wide` (480px) for the DocumentList, or the anchor's width (stretch). Not modal: the rest of the page stays usable; Escape or a click outside closes it.
- **ValueEditor.** One field's value, in a Popover: a TextField labelled with the field's name, an optional muted hint saying what is expected ("A package kind code, e.g. PX pallets…"), then a primary Save (disabled until the value changes) and a ghost Cancel. Enter saves, Escape cancels.
  - **Export dialog:** PDF, Excel and BG415A XML downloads, always: the export is never a gate (decided 2026-10-21). Top to bottom:
    1. PDF summary and Excel (secondary), and a muted line when findings are still open.
    2. "BG415A XML": the LRN, pre-filled with one proposed for the packet (date, "DAI", packet id) and editable.
    3. When values are missing: an amber `attention` Banner ("7 values are missing. You can download the XML now; MISV will reject it until they are filled in."), then the XML button as `secondary`, its label saying so ("BG415A XML · 7 values missing"), then the list of gaps, each "label · missing" with a ghost "Go to field" when it is a draft field (it selects the field in the workspace).
    4. When nothing is missing but the XSD check fails: the `blocker` Banner (error colours mean "XML invalid", §3.2) and a secondary "BG415A XML · fails the schema check". The XSD errors that follow from missing values are not shown: the gap list says the same in the user's words.
    5. When complete and valid: the XML button is the dialog's one `primary` action, labelled "BG415A XML".
    6. "Review XML" (secondary): closes the dialog and opens the Review XML view (§5), which uses the same LRN.
    7. The company's MISV settings, editable by an admin.
  - The incomplete XML leaves each missing element out (never empty, never a placeholder) and starts with a comment listing what is missing, so the file says it is incomplete wherever it is opened.
- **XmlSection.** One part of the BG415A file in the Review XML view (§5): a title (`--text-md`) with an optional muted meta line, then a grid of XmlFields (columns at least 14rem wide, filling the width), then optional nested sections. The `nested` variant (an invoice line inside a goods item) has a smaller title (`--text-sm`, 600), sits on `--color-canvas` with a `--color-border` hairline and `--radius-card`, and is indented by `--space-4`. A section is a `<section>` labelled by its title.
- **XmlField.** One value of the file: a label (`--text-sm`, muted) with the element's name after it (mono `--text-xs`, muted; the full element path on hover), then a ValueChip (value and provenance). An editable value has a ghost icon button with a pencil after the label ("Edit …"), which opens the ValueEditor in a Popover anchored to the field. A value with a code written beside it (a document type such as N730, an addition code such as AK) shows the code after the label.
- **Toast.** Only for events that happen in the background, such as "Export ready". "Saved" lives in the footer.
- **EmptyState.** Inbox: "Drop a packet to start". One line of explanation, no illustrations. It may carry one action ("Choose files").
- **DropOverlay.** While files are dragged over the window: a full-window `--color-action-subtle` wash with a dashed `--color-action` panel saying "Drop to create a packet". It never intercepts clicks (`pointer-events: none`).

## 7. Formatting (`format.ts`)

The format follows the UI locale. The default is **bg**; **en** is also supported.

| Kind | bg | en | Notes |
|---|---|---|---|
| Number | `1 234,56` | `1,234.56` | `Intl.NumberFormat` with grouping always on (CLDR bg skips it for 4 digits); a space-like group separator is replaced by a narrow no-break space |
| Money | `48 320,00 EUR` | `48,320.00 EUR` | ISO code after the amount in both locales; 2 decimals |
| Mass | `1 226,5 kg` | `1,226.5 kg` | up to 3 decimals, trailing zeros trimmed; exact value in the inspector |
| Quantity | `240 PCE` | `240 PCE` | unit code, with the human-readable unit name on hover |
| TARIC / CN | `8481 80 81 90` | same | grouped 4-2-2-2 with thin spaces, mono; copying gives digits only |
| Date | `01.10.2026` | `1 Oct 2026` | trailing literals such as bg ` г.` are dropped; exports use ISO 8601 |
| Country | `TR` | `TR` | ISO-2 code, full name on hover |
| Percent | `2,2%` | `2.2%` | as `Intl` formats it for the locale (no space in bg) |
| Number being edited | `29 800,00` | `29,800.00` | amount, mass, quantity and count fields in an editor: grouped, the stored decimals, no unit (`formatEditable`). On save, `parseEditable` turns it back into `29800.00`; bg also takes a dot as the decimal mark. Codes and text are edited as stored. |

**Never show raw enums, internal keys or IDs.** Every enum value has an i18n label, and a unit test checks that no enum value lacks one.

## 8. Content and voice

- **i18n everywhere.** Every string goes through i18n, keyed by component (`workspace.finding.PKG-01.title`). A test fails if a key is missing in bg or en.
  - Catalogues use ICU MessageFormat, so plurals work per language.
  - Adding a language (ro, sk, it …) means adding one catalogue file and a reviewed glossary, with no code changes (ARCHITECTURE.md §5.7).
  - Layouts must tolerate text up to 40% longer than English: no fixed-width labels.
- **Style:** sentence case, no exclamation marks, no "please", no "successfully".
- **Findings follow one pattern:**
  - **Title:** the problem, e.g. "Package count differs".
  - **Body:** what each source says, and what the draft used and why, e.g. "Packing list 10 PX · CMR 12 PX. Draft uses packing list (precedence)."
  - **Actions:** verbs, e.g. "Use CMR", "Keep packing list", "Enter value".
- **Honest labels:**
  - Estimates say "estimate".
  - Suggestions say "suggestion".
  - The app never implies filing; the footer always reads "Unsigned local draft · not a filing".
- **Terminology.** Use the official Bulgarian customs terms. A broker should confirm the glossary below before M1 copy is final.

| en | bg (verify) |
|---|---|
| customs value | митническа стойност |
| supplementary units | допълнителни мерни единици |
| gross / net mass | бруто / нето маса |
| country of origin | държава на произход |
| commodity code | код на стоката (КН / TARIC) |
| customs office | митническо учреждение |
| declarant / importer | декларатор / вносител |
| packages | опаковки (колети) |

## 9. Interaction

- **Selection.** One selected thing at a time: a field, finding or document. The URL reflects it (`?sel=lines.<key>.commodity_code`), so a link opens that exact field.
- **Saving and undo.**
  - Saves are automatic and immediate. The footer shows "Saving…", then "Saved".
  - `Ctrl+Z` undoes the last command by appending a `Revert` command.
  - Resolved findings keep an "Undo" link.
- **Keyboard:**

  | Key | Action |
  |---|---|
  | `J` / `K` | next / previous finding |
  | `↑ ↓ ← →` | move between table cells |
  | `Enter` | edit or accept |
  | `Esc` | cancel or close |
  | `1`–`3` | choose a candidate |
  | `E` | edit the selected field |
  | `/` | search lines |
  | `?` | show all shortcuts |

  - Shortcuts never fire while the focus is in an input, a select or editable text, or with `Ctrl`, `Alt` or `Cmd` held. `Enter` on another button presses that button, as always.
  - In the attention queue (ARCHITECTURE.md §5.2): `J`/`K` select and focus the next or previous finding; `1`–`3` use that candidate of the selected field (a `ChooseCandidate` command); `Enter` keeps the draft's value (`AcceptFinding`), and the next finding is selected; `E` focuses the inspector's value editor.
  - `Esc` closes the innermost thing: an open Popover first (it takes the key), then the shortcut list, then the inspector (the selection is cleared).

- **Live updates.**
  - New values fade in, with one flash.
  - A row being edited is never re-rendered.
  - If the value in the focused field changes on the server, an inline note appears: "updated while you were editing · use new value". The user's input is not overwritten.
- **Drag and drop.** Supported everywhere. Dropping on the Inbox creates a packet; dropping on a workspace adds files to it.

## 10. Accessibility

- **Contrast.** WCAG 2.2 AA for text and controls. Amber text uses `#92400E`, not the bar colour.
  - `--color-muted` passes on surface and canvas (4.8:1, 4.6:1) but not on `--color-action-subtle` (4.4:1). Inside a selected item (chip, tile, finding card), muted text such as the provenance line uses `--color-body`.
- **Focus ring.** Always visible on keyboard focus: 2px `--color-action`, with a 2px offset.
- **Real elements.** Everything interactive is a real `button` or `a`. Grids use the ARIA grid pattern.
- **Evidence has a text alternative.** The inspector shows the cited text line, not only the polygon.
- **Motion.** `prefers-reduced-motion` is respected.

## 11. Out of scope for v1, but already planned for

- **Dark mode.** Semantic tokens make it a matter of writing a second token file.
- **Comfortable density.** Toggling it changes the row height and spacing tokens only.
- **Mobile capture (M4).** It reuses the tokens and the DocumentChip, FindingCard and Button components.
