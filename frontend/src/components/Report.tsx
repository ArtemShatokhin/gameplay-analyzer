import { Children, useLayoutEffect, useMemo, useRef, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { TimeText } from "./TimeText";

/** Elements whose own text may carry times; each gets its strings turned into seek links. */
const TEXT_TAGS = ["p", "li", "td", "th", "strong", "em", "h1", "h2", "h3", "h4"] as const;

type Props = {
  text: string;
  onSeek: (t: number) => void;
  /** Given, finding numbers ("#7") become links that show the finding. */
  onFinding?: (n: number) => void;
  className?: string;
};

/** The analysis agent's Markdown (headings, lists, tables), as a role report or a chat answer: every time in it a link
 *  into the recording, and finding numbers links to the findings when `onFinding` is given. Raw HTML is not rendered. */
export function Report({ text, onSeek, onFinding, className = "well report" }: Props) {
  // The components stay the same object across renders, so the text is not rebuilt as the playhead moves.
  const seek = useRef(onSeek);
  const find = useRef(onFinding);
  useLayoutEffect(() => {
    seek.current = onSeek;
    find.current = onFinding;
  });
  const linksFindings = !!onFinding;
  const components = useMemo(() => {
    const linked = (children: ReactNode) =>
      Children.map(children, (child) =>
        typeof child === "string" ? (
          <TimeText
            text={child}
            onSeek={(t) => seek.current(t)}
            onFinding={linksFindings ? (n) => find.current?.(n) : undefined}
          />
        ) : (
          child
        ),
      );
    const map = Object.fromEntries(
      TEXT_TAGS.map((Tag) => [Tag, ({ children }: { children?: ReactNode }) => <Tag>{linked(children)}</Tag>]),
    ) as Components;
    // Wide tables scroll inside the panel instead of stretching it.
    map.table = ({ children }) => (
      <div className="table-scroll">
        <table>{children}</table>
      </div>
    );
    return map;
  }, [linksFindings]);

  return (
    <div className={className}>
      <Markdown remarkPlugins={[remarkGfm]} components={components}>
        {text}
      </Markdown>
    </div>
  );
}
