/**
 * Attention-queue shortcuts (ARCHITECTURE.md §5.2, DESIGN.md §9): J/K move between findings,
 * 1–3 use a candidate, Enter keeps the draft's value, E edits the field, ? shows the list,
 * Escape closes the list, else the inspector. They never fire while the user types, with a
 * modifier held, or when a Popover already took the key (it prevents the default).
 */
import { useEffect, useEffectEvent } from "react";

export type QueueShortcuts = {
  /** Move the selection by one finding (+1 next, −1 previous). */
  move: (step: 1 | -1) => void;
  /** Use the selected field's n-th candidate (1-based). */
  choose: (n: number) => void;
  accept: () => void;
  edit: () => void;
  /** Close the inspector (clear the selection); null when nothing is selected. */
  close: (() => void) | null;
  helpOpen: boolean;
  toggleHelp: () => void;
  closeHelp: () => void;
};

/** FindingCard marks its header with this: there Enter accepts instead of pressing the button. */
const ACCEPTS_ENTER = "data-finding-header";

function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

/** Enter on another button or link presses it, as it always does. */
function pressesControl(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const control = target.closest("button, a, summary");
  return control !== null && !control.hasAttribute(ACCEPTS_ENTER);
}

/** What a key does, or null to leave it to the browser. */
export function shortcutFor(event: KeyboardEvent, actions: QueueShortcuts): (() => void) | null {
  if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) {
    return null;
  }
  switch (event.key) {
    case "j":
    case "J":
      return () => actions.move(1);
    case "k":
    case "K":
      return () => actions.move(-1);
    case "1":
    case "2":
    case "3":
      return () => actions.choose(Number(event.key));
    case "Enter":
      return pressesControl(event.target) ? null : actions.accept;
    case "e":
    case "E":
      return actions.edit;
    case "?":
      return actions.toggleHelp;
    case "Escape":
      return actions.helpOpen ? actions.closeHelp : actions.close;
    default:
      return null;
  }
}

/** Listens on the window while enabled (not while the export dialog is open). */
export function useQueueShortcuts(enabled: boolean, actions: QueueShortcuts) {
  const onKey = useEffectEvent((event: KeyboardEvent) => {
    const run = shortcutFor(event, actions);
    if (!run) return;
    event.preventDefault();
    run();
  });
  useEffect(() => {
    if (!enabled) return;
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enabled]);
}
