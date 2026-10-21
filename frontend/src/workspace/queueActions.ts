/** What the attention-queue shortcuts do to the workspace (see queueShortcuts.ts). */
import type { CommandRequest, PacketView } from "../api/packets";
import type { Finding } from "./fields";
import { resolve, type Selection } from "./InspectorPane";
import type { QueueShortcuts } from "./queueShortcuts";

export type QueueContext = {
  view: PacketView | undefined;
  /** The open findings in queue order (blockers excluded: they are a banner). */
  queue: readonly Finding[];
  selection: Selection | null;
  helpOpen: boolean;
  select: (selection: Selection) => void;
  /** Clear the selection, which closes the inspector. */
  deselect: () => void;
  /** Move keyboard focus to the selected finding card. */
  focusFinding: () => void;
  focusEditor: () => void;
  setHelpOpen: (open: boolean) => void;
  onCommand: (request: CommandRequest) => void;
};

const findingSelection = (finding: Finding): Selection => ({
  kind: "finding",
  findingId: finding.finding_id,
  field: "",
});

export function queueActions(context: QueueContext): QueueShortcuts {
  const { view, queue, selection } = context;
  const index =
    selection?.kind === "finding" ? queue.findIndex((f) => f.finding_id === selection.findingId) : -1;
  const target = view ? resolve(view, selection) : null;

  const selectAt = (at: number) => {
    const finding = queue[Math.max(0, Math.min(queue.length - 1, at))];
    if (!finding) return;
    context.select(findingSelection(finding));
    context.focusFinding();
  };

  return {
    move: (step) => selectAt(index < 0 ? (step > 0 ? 0 : queue.length - 1) : index + step),
    choose: (n) => {
      const field = target?.field;
      const candidate = field?.decision.candidates?.[n - 1];
      const observationId = candidate?.observation_ids[0];
      if (!target || !candidate || !observationId || candidate.value === field?.value) return;
      context.onCommand({
        kind: "ChooseCandidate",
        target: target.path,
        observation_id: observationId,
        before: field?.value ?? null,
      });
    },
    accept: () => {
      const finding = queue[index];
      if (!finding) return;
      const template = finding.actions.find((action) => action.kind === "AcceptFinding");
      context.onCommand({
        kind: "AcceptFinding",
        target: template?.target ?? finding.targets[0] ?? "",
        finding_id: finding.finding_id,
      });
      // The accepted finding leaves the queue; the next one takes its place.
      const next = queue[index + 1] ?? queue[index - 1];
      if (next) {
        context.select(findingSelection(next));
        context.focusFinding();
      }
    },
    edit: () => {
      if (target) context.focusEditor();
    },
    close: selection ? context.deselect : null,
    helpOpen: context.helpOpen,
    toggleHelp: () => context.setHelpOpen(!context.helpOpen),
    closeHelp: () => context.setHelpOpen(false),
  };
}
