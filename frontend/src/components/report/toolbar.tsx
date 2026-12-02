"use client";

import { type Editor, useEditorState } from "@tiptap/react";
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  Bold,
  FilePlus2,
  Italic,
  List,
  ListOrdered,
  type LucideIcon,
  Minus,
  Plus,
  Quote,
  Redo2,
  Underline,
  Undo2,
} from "lucide-react";

import { cn } from "@/lib/cn";

const STYLES = [
  { value: "p", label: "Normal text" },
  { value: "1", label: "Title" },
  { value: "2", label: "Heading" },
  { value: "3", label: "Small heading" },
] as const;

function ToolButton({
  icon: Icon,
  label,
  keys,
  active = false,
  disabled = false,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  keys?: string;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      title={keys ? `${label} (${keys})` : label}
      aria-label={label}
      aria-pressed={active}
      disabled={disabled}
      // Keep the cursor where it is in the text.
      onMouseDown={(event) => event.preventDefault()}
      onClick={onClick}
      className={cn(
        "grid size-9 shrink-0 place-items-center rounded-md transition-colors disabled:opacity-40",
        active
          ? "bg-chart-blue/15 text-chart-blue"
          : "text-ink hover:bg-terrain",
      )}
    >
      <Icon aria-hidden className="size-[18px]" />
    </button>
  );
}

const Divider = () => (
  <span aria-hidden className="mx-1 h-6 w-px shrink-0 bg-rule" />
);

/** The row of buttons above the page, like a word processor's, with only what reports need. */
export function Toolbar({
  editor,
  onInsert,
}: {
  editor: Editor;
  onInsert: () => void;
}) {
  const state = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      style: e.isActive("heading", { level: 1 })
        ? "1"
        : e.isActive("heading", { level: 2 })
          ? "2"
          : e.isActive("heading", { level: 3 })
            ? "3"
            : "p",
      bold: e.isActive("bold"),
      italic: e.isActive("italic"),
      underline: e.isActive("underline"),
      bullets: e.isActive("bulletList"),
      numbers: e.isActive("orderedList"),
      quote: e.isActive("blockquote"),
      center: e.isActive({ textAlign: "center" }),
      right: e.isActive({ textAlign: "right" }),
      canUndo: e.can().undo(),
      canRedo: e.can().redo(),
      onText: e.isActive("paragraph") || e.isActive("heading"),
    }),
  });
  const mac =
    typeof navigator !== "undefined" &&
    /Mac|iPhone|iPad/.test(navigator.platform);
  const mod = mac ? "⌘" : "Ctrl";
  const run = () => editor.chain().focus();

  return (
    <div className="flex items-center">
      <div
        role="toolbar"
        aria-label="Formatting"
        className="flex min-w-0 flex-1 items-center gap-0.5 overflow-x-auto px-2 py-1.5 [scrollbar-width:none]"
      >
        <ToolButton
          icon={Undo2}
          label="Undo"
          keys={`${mod}+Z`}
          disabled={!state.canUndo}
          onClick={() => run().undo().run()}
        />
        <ToolButton
          icon={Redo2}
          label="Redo"
          keys={`${mod}+Shift+Z`}
          disabled={!state.canRedo}
          onClick={() => run().redo().run()}
        />
        <Divider />
        <label className="sr-only" htmlFor="report-style">
          Text style
        </label>
        <select
          id="report-style"
          value={state.style}
          disabled={!state.onText}
          onChange={(event) => {
            const value = event.target.value;
            if (value === "p") run().setParagraph().run();
            else
              run()
                .setHeading({ level: Number(value) as 1 | 2 | 3 })
                .run();
          }}
          className="h-9 w-36 shrink-0 rounded-md border border-rule bg-paper px-2 text-sm font-medium disabled:opacity-40"
        >
          {STYLES.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
        <Divider />
        <ToolButton
          icon={Bold}
          label="Bold"
          keys={`${mod}+B`}
          active={state.bold}
          onClick={() => run().toggleBold().run()}
        />
        <ToolButton
          icon={Italic}
          label="Italic"
          keys={`${mod}+I`}
          active={state.italic}
          onClick={() => run().toggleItalic().run()}
        />
        <ToolButton
          icon={Underline}
          label="Underline"
          keys={`${mod}+U`}
          active={state.underline}
          onClick={() => run().toggleUnderline().run()}
        />
        <Divider />
        <ToolButton
          icon={List}
          label="Bullet list"
          active={state.bullets}
          onClick={() => run().toggleBulletList().run()}
        />
        <ToolButton
          icon={ListOrdered}
          label="Numbered list"
          active={state.numbers}
          onClick={() => run().toggleOrderedList().run()}
        />
        <ToolButton
          icon={Quote}
          label="Quote"
          active={state.quote}
          onClick={() => run().toggleBlockquote().run()}
        />
        <Divider />
        <ToolButton
          icon={AlignLeft}
          label="Align left"
          active={!state.center && !state.right}
          onClick={() => run().setTextAlign("left").run()}
        />
        <ToolButton
          icon={AlignCenter}
          label="Centre"
          active={state.center}
          onClick={() => run().setTextAlign("center").run()}
        />
        <ToolButton
          icon={AlignRight}
          label="Align right"
          active={state.right}
          onClick={() => run().setTextAlign("right").run()}
        />
        <Divider />
        <ToolButton
          icon={Minus}
          label="Line across the page"
          onClick={() => run().setHorizontalRule().run()}
        />
        <ToolButton
          icon={FilePlus2}
          label="Start a new page"
          keys={`${mod}+Enter`}
          onClick={() => run().setPageBreak().run()}
        />
      </div>
      {/* Outside the scrolling row, so it is always in reach on a phone. */}
      <button
        type="button"
        onMouseDown={(event) => event.preventDefault()}
        onClick={onInsert}
        className="mr-2 ml-1 inline-flex h-9 shrink-0 items-center gap-1.5 rounded-md bg-chart-blue px-3 text-sm font-semibold text-chart-blue-ink hover:bg-chart-blue/90"
      >
        <Plus aria-hidden className="size-4" />
        Insert
      </button>
    </div>
  );
}
