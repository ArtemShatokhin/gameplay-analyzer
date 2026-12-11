/** Characters of the name kept beside the extension, so the end of a long recording name stays readable. */
const TAIL = 8;

/** A file name truncated in the middle: the extension and the last few characters stay visible. */
export function FileName({ name }: { name: string }) {
  const dot = name.lastIndexOf(".");
  const base = dot > 0 ? name.slice(0, dot) : name;
  const ext = dot > 0 ? name.slice(dot) : "";
  const cut = Math.max(0, base.length - TAIL);
  return (
    <span className="fname" title={name}>
      <span className="fname-head">{base.slice(0, cut)}</span>
      <span className="fname-tail">{base.slice(cut) + ext}</span>
    </span>
  );
}
