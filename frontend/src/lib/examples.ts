import type { Controls } from "@/lib/api/client";

const plain = (label: string) => label.replace(/\s*\(.*?\)/g, "").toLowerCase();

/** Requests built from this file's own columns, to show what can be asked. */
export function exampleRequests(controls: Controls): string[] {
  const main = controls.measures.find(
    (m) => m.id === controls.recommended.measure,
  );
  const other = controls.measures.find(
    (m) => m.id !== main?.id && !m.id.startsWith("__"),
  );
  const group = controls.groups[0];
  const value = group?.values[0];
  const out: string[] = [];
  if (main && value) out.push(`${plain(main.label)} for ${value}`);
  if (other && group)
    out.push(`average ${plain(other.label)} by ${plain(group.label)}`);
  return out;
}

/** One longer example for an empty question box, from this file's own columns. */
export function examplePlaceholder(
  controls: Controls | undefined,
): string | undefined {
  if (!controls) return undefined;
  const main = controls.measures.find(
    (m) => m.id === controls.recommended.measure,
  );
  const group = controls.groups[0];
  const second = controls.groups[1];
  const value = group?.values[0];
  if (!main) return undefined;
  let text = `e.g. ${plain(main.label)}`;
  if (value) text += ` for ${value}`;
  if (controls.date_max) text += " over the last 12 months";
  if (second) text += `, by ${plain(second.label)}`;
  return text;
}
