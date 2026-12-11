import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import {
  api,
  ask,
  body,
  frameUrl,
  type ChatMessage,
  type Conversation,
  type FrameRef,
  type Job,
  type RoleInfo,
} from "../api/client";
import { queries } from "../api/queries";
import { clock, isActive, when } from "../format";
import { describe } from "./Activity";
import { Icon } from "./icons";
import { Report } from "./Report";
import { FrameStrip } from "./StepOutputs";
import { TimeText } from "./TimeText";

type Props = {
  job: Job;
  onSeek: (t: number) => void;
  /** Shows finding #n (the agent's numbering). */
  onFinding: (n: number) => void;
  onOpenFrame: (frame: FrameRef) => void;
  /** Expanded: the panel takes the page up to the navigation, over the recording's column. */
  wide: boolean;
  onWide: (wide: boolean) => void;
};

type ToolCall = { tool: string; input: Record<string, unknown>; output?: string; is_error?: boolean };
/** An answer as it streams in: its text pieces and finished tool calls, in the order they came. */
type Part = { kind: "text"; text: string } | ({ kind: "tool" } & ToolCall);
type Pending = { question: string; parts: Part[] };

/** Example questions on an empty conversation, after the ones in backend/chat/AGENTS.md; the third rewords its "why is
 *  this finding flagged?" for a chat with no finding open. Choosing one fills the box and puts the cursor in it; it
 *  doesn't ask by itself. */
const EXAMPLES = [
  "What did the economy designer find?",
  "Show me the first shop visit.",
  "Which findings did the proof check dispute, and why?",
];

/** Chat with the analysis agent about one run: its conversations, kept and reopened; answers streamed in, with times,
 *  finding numbers and the frames it looked at linked to the recording. The run page's fourth view; it takes questions
 *  once the run has ended, and can expand to the navigation. */
export function ChatPanel({ job, onSeek, onFinding, onOpenFrame, wide, onWide }: Props) {
  const queryClient = useQueryClient();
  const active = isActive(job);
  const conversations = useQuery({ ...queries.conversations(job.id), enabled: !active });
  const roles = useQuery(queries.roles());
  const list = conversations.data ?? [];
  // The conversation picked: its id, "new" for a blank one, or nothing for the newest.
  const [chosen, setChosen] = useState<string>();
  const currentId = chosen === "new" ? undefined : (chosen ?? list[0]?.id);

  const [pending, setPending] = useState<Pending | null>(null);
  const [question, setQuestion] = useState("");
  const messages = useQuery({ ...queries.messages(currentId ?? "", !!pending), enabled: !!currentId });

  const send = useMutation({
    mutationFn: async (text: string) => {
      let id = currentId;
      if (!id) {
        const started = await body(api.POST("/jobs/{job_id}/conversations", { params: { path: { job_id: job.id } } }));
        queryClient.setQueryData<Conversation[]>(["conversations", job.id], (old) => [started, ...(old ?? [])]);
        setChosen(started.id);
        id = started.id;
      }
      let status = "done";
      let failed: string | undefined;
      await ask(id, text, (event) => {
        if (event.type === "text")
          setPending((p) => {
            if (!p) return p;
            const last = p.parts[p.parts.length - 1];
            return last?.kind === "text"
              ? { ...p, parts: [...p.parts.slice(0, -1), { kind: "text", text: last.text + event.text }] }
              : { ...p, parts: [...p.parts, { kind: "text", text: event.text }] };
          });
        else if (event.type === "tool")
          setPending((p) => p && { ...p, parts: [...p.parts, { ...event, kind: "tool" }] });
        else if (event.type === "done") status = event.status;
        else failed = event.message;
      });
      if (failed) throw new Error(failed);
      return { id, status };
    },
    onMutate: (text) => setPending({ question: text, parts: [] }),
    onSettled: async (result) => {
      const id = result?.id ?? currentId;
      // The saved messages replace the streamed draft once they are in, so nothing jumps.
      await Promise.all([
        id ? queryClient.invalidateQueries({ queryKey: ["messages", id] }) : null,
        queryClient.invalidateQueries({ queryKey: ["conversations", job.id] }),
        queryClient.invalidateQueries({ queryKey: ["costs"] }),
      ]);
      setPending(null);
    },
  });

  const saved = messages.data ?? [];
  // A page that left mid-answer, or another tab: the question is saved and the answer still being written. Not after
  // this page's own answer failed: that question will get no answer.
  const waiting = !pending && !send.error && saved[saved.length - 1]?.role === "user";
  // While streaming, the question shows from the draft; the saved copy, if already in, is left out.
  const shown =
    pending && saved[saved.length - 1]?.role === "user" && saved[saved.length - 1].text === pending.question
      ? saved.slice(0, -1)
      : saved;
  const busy = !!pending || waiting;

  const log = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  // The panel reaches the window's foot from wherever it starts on screen (under the page head, or at the top once its
  // column sticks), so the question box sits at the bottom. The stylesheet reads its top as --top.
  useLayoutEffect(() => {
    const el = panel.current;
    if (!el) return;
    const place = () => el.style.setProperty("--top", `${Math.max(0, el.getBoundingClientRect().top)}px`);
    place();
    window.addEventListener("scroll", place, { passive: true });
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place);
      window.removeEventListener("resize", place);
    };
  }, [wide]);
  // The conversation follows new text only while the reader is at its end; scrolling up to reread stops it.
  const following = useRef(true);
  // Set by the first question asked here: opening the page never scrolls it to the chat.
  const asked = useRef(false);
  useEffect(() => {
    if (log.current && following.current) log.current.scrollTop = log.current.scrollHeight;
  }, [shown.length, pending]);
  const sending = !!pending;
  useEffect(() => {
    // On a question sent or an answer saved, a panel in view that reaches past the bottom of the window brings its
    // question box up. Never while text streams in, which would pull a reader watching the video away from it.
    const box = panel.current?.getBoundingClientRect();
    if (asked.current && box && box.top < window.innerHeight && box.bottom > window.innerHeight)
      window.scrollBy({ top: box.bottom - window.innerHeight });
  }, [shown.length, sending]);
  useEffect(() => {
    if (!wide) return;
    // Esc collapses the chat, unless a frame opened from it is on top: Esc closes that first.
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && !document.querySelector("dialog[open]") && onWide(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [wide, onWide]);

  // A time or finding in the chat collapses it, so the recording it moves to is in view.
  const seek = (t: number) => {
    onWide(false);
    onSeek(t);
  };
  const finding = (n: number) => {
    onWide(false);
    onFinding(n);
  };

  const submit = () => {
    const text = question.trim();
    if (!text || busy || active) return;
    setQuestion("");
    following.current = true;
    asked.current = true;
    send.mutate(text);
  };
  const tool = (call: ToolCall, key: string | number) => (
    <ToolLine
      key={key}
      call={call}
      job={job}
      roles={roles.data ?? {}}
      onSeek={seek}
      onFinding={finding}
      onOpenFrame={onOpenFrame}
    />
  );

  return (
    <section className={`card panel chat${wide ? " wide" : ""}`} aria-label="Chat" ref={panel}>
      <div className="chat-head">
        <h2 className="chat-title">Chat</h2>
        {!active && (
          <select
            className="select small"
            aria-label="Conversation"
            value={currentId ?? "new"}
            disabled={busy && !waiting}
            onChange={(e) => setChosen(e.target.value)}
          >
            {!currentId && <option value="new">New conversation</option>}
            {list.map((c) => (
              <option key={c.id} value={c.id}>
                {c.title ?? "No question yet"} · {when(c.created_at)}
              </option>
            ))}
          </select>
        )}
        <div className="chat-actions">
          {!active && (
            <button className="btn small" disabled={!!pending || !currentId} onClick={() => setChosen("new")}>
              <Icon.Chat size={13} />
              <span>New</span>
            </button>
          )}
          <button
            className="btn small icon"
            aria-label={wide ? "Collapse" : "Expand"}
            title={wide ? "Collapse" : "Expand"}
            aria-pressed={wide}
            onClick={() => onWide(!wide)}
          >
            {wide ? <Icon.Collapse size={14} /> : <Icon.Expand size={14} />}
          </button>
        </div>
      </div>

      <div
        className="chat-log"
        ref={log}
        aria-live="polite"
        onScroll={(e) => {
          const el = e.currentTarget;
          // Within a pixel of the end: browsers report fractional scroll positions.
          following.current = el.scrollHeight - el.scrollTop - el.clientHeight <= 1;
        }}
      >
        {shown.length === 0 && !pending && !active && (
          <ul className="examples" aria-label="Example questions">
            {EXAMPLES.map((q) => (
              <li key={q}>
                <button
                  type="button"
                  className="example"
                  onClick={() => {
                    setQuestion(q);
                    field.current?.focus();
                  }}
                >
                  <span>{q}</span>
                  <Icon.Arrow size={14} />
                </button>
              </li>
            ))}
          </ul>
        )}
        <Messages messages={shown} onSeek={seek} onFinding={finding} tool={tool} />
        {pending && (
          <>
            <p className="msg user">{pending.question}</p>
            <div className="msg answer-block">
              {pending.parts.map((part, i) =>
                part.kind === "text" ? (
                  <Report key={i} text={part.text} onSeek={seek} onFinding={finding} className="report answer" />
                ) : (
                  tool(part, i)
                ),
              )}
              {send.isPending && (
                <p className="muted chat-wait" role="status">
                  Answering…
                </p>
              )}
            </div>
          </>
        )}
        {waiting && (
          <p className="muted chat-wait" role="status">
            Still answering…
          </p>
        )}
        {send.data?.status === "budget" && !pending && (
          <p className="muted chat-wait">The answer stopped at the conversation’s budget.</p>
        )}
        {send.error && <p className="error-text">{send.error.message}</p>}
      </div>

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <textarea
          ref={field}
          className="text-input"
          aria-label="Your question"
          placeholder={active ? "The chat opens when the run finishes" : "Ask about this run"}
          disabled={active}
          rows={2}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <button className="btn primary" disabled={!question.trim() || busy || active}>
          <span>Ask</span>
        </button>
      </form>
    </section>
  );
}

type MessagesProps = {
  messages: ChatMessage[];
  onSeek: (t: number) => void;
  onFinding: (n: number) => void;
  tool: (call: ToolCall, key: string) => ReactNode;
};

/** The saved conversation: questions, answers, and each tool call with its result's outcome. */
function Messages({ messages, onSeek, onFinding, tool }: MessagesProps) {
  const results = new Map(messages.filter((m) => m.role === "tool").map((m) => [m.tool_use_id, m]));
  return (
    <>
      {messages.map((m, i) => {
        if (m.role === "user")
          return (
            <p key={i} className="msg user">
              {m.text}
            </p>
          );
        if (m.role === "tool") return null;
        return (
          <div key={i} className="msg answer-block">
            {m.tool_calls.map((c) => {
              const result = results.get(c.id);
              return tool({ tool: c.name, input: c.input, output: result?.text, is_error: result?.is_error }, c.id);
            })}
            {m.text && <Report text={m.text} onSeek={onSeek} onFinding={onFinding} className="report answer" />}
          </div>
        );
      })}
    </>
  );
}

type ToolLineProps = {
  call: ToolCall;
  job: Job;
  roles: Record<string, RoleInfo>;
  onSeek: (t: number) => void;
  onFinding: (n: number) => void;
  onOpenFrame: (frame: FrameRef) => void;
};

/** A tool call in words; a grab shows the frame it took, a look the key frames it looked through. */
function ToolLine({ call, job, roles, onSeek, onFinding, onOpenFrame }: ToolLineProps) {
  const frames = useQuery({ ...queries.frames(job.id, job), enabled: call.tool === "look" });
  const { text, detail } = describe(call, roles);
  const num = (v: unknown) => (typeof v === "number" ? v : undefined);
  const t = num(call.input.t);
  const [start, end] = [num(call.input.start), num(call.input.end)];
  const seen =
    call.tool === "look" && start !== undefined && end !== undefined
      ? (frames.data ?? []).filter((f) => f.t >= start && f.t <= end)
      : [];
  return (
    <div className={`chat-tool${call.is_error ? " failed" : ""}`}>
      <span>
        <TimeText text={text} onSeek={onSeek} onFinding={onFinding} />
        {call.is_error && <span className="error-text"> (failed)</span>}
      </span>
      {detail && <span className="detail">{detail}</span>}
      {call.tool === "grab" && t !== undefined && !call.is_error && (
        <button
          className="chat-frame"
          aria-label={`Open the frame at ${clock(t)}`}
          onClick={() => onOpenFrame({ video_id: job.video_id, t, kind: "grab" })}
        >
          <img src={frameUrl(job.video_id, t)} alt={`Frame at ${clock(t)}`} loading="lazy" />
        </button>
      )}
      {seen.length > 0 && (
        <FrameStrip
          frames={seen}
          label={`Key frames from ${clock(start!)} to ${clock(end!)}`}
          onOpenFrame={onOpenFrame}
        />
      )}
    </div>
  );
}
