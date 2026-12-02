"use client";

import { mergeAttributes, Node } from "@tiptap/core";
import {
  NodeViewWrapper,
  ReactNodeViewRenderer,
  type ReactNodeViewProps,
} from "@tiptap/react";
import { ArrowDown, ArrowUp, GripVertical, Trash2 } from "lucide-react";

import { Chart } from "@/components/analysis/chart";
import type { ChartSpec } from "@/lib/api/client";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    pageBreak: { setPageBreak: () => ReturnType };
  }
}

/** Move the block at `pos` one place up or down. */
function moveBlock(props: ReactNodeViewProps, direction: -1 | 1) {
  const { editor, node, getPos } = props;
  const pos = getPos();
  if (typeof pos !== "number") return;
  const { doc } = editor.state;
  const $pos = doc.resolve(pos);
  const index = $pos.index();
  const parent = $pos.parent;
  if (direction === -1 && index === 0) return;
  if (direction === 1 && index >= parent.childCount - 1) return;
  const tr = editor.state.tr.delete(pos, pos + node.nodeSize);
  if (direction === -1) {
    const before = parent.child(index - 1);
    tr.insert(pos - before.nodeSize, node);
  } else {
    const after = parent.child(index + 1);
    tr.insert(pos + after.nodeSize, node);
  }
  editor.view.dispatch(tr.scrollIntoView());
}

function BlockTools(props: ReactNodeViewProps & { label: string }) {
  const { editor, deleteNode, label } = props;
  if (!editor.isEditable) return null;
  const button =
    "grid size-8 place-items-center rounded-md text-ink-muted hover:bg-terrain hover:text-ink";
  return (
    <div
      contentEditable={false}
      className="absolute -top-3 right-2 z-10 flex items-center gap-0.5 rounded-lg border border-rule bg-paper p-0.5 opacity-0 shadow-sm transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 group-[.is-picked]:opacity-100 print:hidden"
    >
      <span
        data-drag-handle
        draggable
        title={`Drag to move this ${label}`}
        className={`${button} cursor-grab active:cursor-grabbing`}
      >
        <GripVertical aria-hidden className="size-4" />
      </span>
      <button
        type="button"
        title="Move up"
        aria-label={`Move ${label} up`}
        className={button}
        onClick={() => moveBlock(props, -1)}
      >
        <ArrowUp aria-hidden className="size-4" />
      </button>
      <button
        type="button"
        title="Move down"
        aria-label={`Move ${label} down`}
        className={button}
        onClick={() => moveBlock(props, 1)}
      >
        <ArrowDown aria-hidden className="size-4" />
      </button>
      <button
        type="button"
        title="Remove"
        aria-label={`Remove ${label}`}
        className={button}
        onClick={() => deleteNode()}
      >
        <Trash2 aria-hidden className="size-4" />
      </button>
    </div>
  );
}

function ChartView(props: ReactNodeViewProps) {
  const spec = props.node.attrs.spec as ChartSpec | null;
  return (
    <NodeViewWrapper
      data-chart=""
      className={`group relative my-4 rounded-lg border p-1 sm:p-3 ${props.selected ? "is-picked border-chart-blue" : "border-transparent hover:border-rule"}`}
    >
      <BlockTools {...props} label="chart" />
      <div contentEditable={false} className="select-none">
        {spec ? (
          <Chart spec={spec} />
        ) : (
          <p className="text-sm text-ink-muted">
            This chart could not be shown.
          </p>
        )}
      </div>
    </NodeViewWrapper>
  );
}

/** A chart, with its numbers inside, so the report stays as written. */
export const ChartNode = Node.create({
  name: "chart",
  group: "block",
  atom: true,
  draggable: true,
  selectable: true,
  addAttributes() {
    return {
      spec: {
        default: null,
        parseHTML: (element) => {
          try {
            return JSON.parse(element.getAttribute("data-spec") ?? "null");
          } catch {
            return null;
          }
        },
        renderHTML: (attrs) => ({ "data-spec": JSON.stringify(attrs.spec) }),
      },
    };
  },
  parseHTML: () => [{ tag: "div[data-chart]" }],
  renderHTML: ({ HTMLAttributes }) => [
    "div",
    mergeAttributes(HTMLAttributes, { "data-chart": "" }),
  ],
  addNodeView() {
    return ReactNodeViewRenderer(ChartView);
  },
});

function PageBreakView(props: ReactNodeViewProps) {
  return (
    <NodeViewWrapper
      data-page-break=""
      className={`group relative my-6 flex items-center gap-3 text-xs font-semibold tracking-wide text-ink-muted uppercase ${props.selected ? "is-picked" : ""}`}
    >
      <BlockTools {...props} label="page break" />
      <span className="h-px flex-1 border-t-2 border-dashed border-rule" />
      New page
      <span className="h-px flex-1 border-t-2 border-dashed border-rule" />
    </NodeViewWrapper>
  );
}

/** What follows starts on a new page of the PDF. */
export const PageBreak = Node.create({
  name: "pageBreak",
  group: "block",
  atom: true,
  draggable: true,
  selectable: true,
  parseHTML: () => [{ tag: "div[data-page-break]" }],
  renderHTML: ({ HTMLAttributes }) => [
    "div",
    mergeAttributes(HTMLAttributes, { "data-page-break": "" }),
  ],
  addNodeView() {
    return ReactNodeViewRenderer(PageBreakView);
  },
  addCommands() {
    return {
      setPageBreak:
        () =>
        ({ chain }) =>
          chain()
            .insertContent([{ type: "pageBreak" }, { type: "paragraph" }])
            .run(),
    };
  },
  addKeyboardShortcuts() {
    return { "Mod-Enter": () => this.editor.commands.setPageBreak() };
  },
});
