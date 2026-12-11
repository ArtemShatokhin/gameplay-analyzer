"""The agent loop: a model node and a tools node in a small LangGraph graph. It runs until the model ends its turn
with nothing left to do, or until its cost passes the budget.

- Tool errors go back to the model as an `is_error` result with the message; the model corrects itself.
- Ending the turn early is answered with what is still missing (the toolbox says what).
- Any other stop reason (max_tokens, refusal) fails the step.
- With `stop_when_done`, the run ends right after the tool call that leaves nothing unfinished (a verdict
  tool), instead of asking the model for one more turn whose output nobody reads.
- The conversation is append-only and cached: the system prompt and the request carry `cache_control`, and replies
  go back exactly as the SDK sends them (thinking blocks included).
- Images never enter the graph state: tool results hold a reference, and the image blocks live in this object for
  the run. The graph has no checkpointer, so a step that stops part-way runs again from its start.
"""

import sys
from collections.abc import Callable, MutableMapping
from dataclasses import dataclass
from typing import Any, Protocol, TypedDict, cast

from langgraph.graph import END, START, StateGraph

from gameplay_agent_kit.calls import THINKING, call, dump_block
from gameplay_core.models import ModelUsage, ToolCall

DONE, BUDGET = "done", "budget"


class Toolbox(Protocol):
    tools: list[dict]  # strict tool definitions

    def run(self, name: str, args: dict) -> str | list[dict]:
        """A tool's result (text, or content blocks with images). Raise on bad input: the message goes back."""
        ...

    def unfinished(self) -> str | None:
        """None when the work is done; otherwise what to tell the model when it ends its turn."""
        ...


@dataclass(frozen=True)
class AgentConfig:
    model: str
    effort: str
    budget_usd: float


class _State(TypedDict):
    messages: list[dict]
    spent: float
    next: str  # "model", "tools", DONE or BUDGET


class Agent:
    def __init__(
        self,
        client: Any,
        config: AgentConfig,
        system: str,
        toolbox: Toolbox,
        record: Callable[[ModelUsage], None],
        stop_when_done: bool = False,
        on_tool_call: Callable[[ToolCall], None] | None = None,
        *,
        system_blocks: list[dict] | None = None,
        images: MutableMapping[str, dict] | None = None,
        checkpointer: Any = False,
        on_text: Callable[[str], None] | None = None,
    ):
        """A step's agent needs the first six. To continue a saved conversation (the chat): its exact
        `system_blocks`, `images` kept in the object store, a `checkpointer` for its thread, and `on_text` to stream
        the reply."""
        self.client, self.config, self.toolbox, self.record = client, config, toolbox, record
        self.on_tool_call = on_tool_call  # each tool call as it ends, for the run page's live feed
        self.on_text = on_text
        self.stop_when_done = stop_when_done
        self.system = system_blocks or [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        self.images: MutableMapping[str, dict] = {} if images is None else images
        self.messages: list[dict] = []
        self.spent = 0.0
        graph = StateGraph(_State)
        graph.add_node("model", self._model)
        graph.add_node("tools", self._tools)
        graph.add_edge(START, "model")
        graph.add_conditional_edges("model", self._route, ["model", "tools", END])
        graph.add_conditional_edges("tools", self._route, ["model", END])
        self.graph = graph.compile(checkpointer=checkpointer)

    def run(self, first: str | list[dict]) -> str:
        """Runs from the first user message to the end; returns DONE or BUDGET. `self.messages` keeps the
        conversation (without image bytes) and `self.spent` its cost."""
        content = first if isinstance(first, str) else [self._stash("first", k, b) for k, b in enumerate(first)]
        state = {"messages": [{"role": "user", "content": content}], "spent": 0.0, "next": "model"}
        # LangGraph's default recursion limit (25 steps) would stop a run of more than 12 turns; the budget is the
        # only stop.
        out = cast(Any, self.graph).invoke(state, config={"recursion_limit": sys.maxsize})
        self.messages, self.spent = out["messages"], out["spent"]
        return out["next"]

    def history(self, thread_id: str) -> list[dict]:
        """The messages a checkpointed thread holds so far (empty before its first turn)."""
        config: Any = {"configurable": {"thread_id": thread_id}}
        return list(self.graph.get_state(config).values.get("messages") or [])

    def turn(self, thread_id: str, new: list[dict], seed: list[dict] | None = None) -> str:
        """Continues the conversation on a checkpointed thread with `new` messages (a question, and the chat's
        rules as a `system` message after it); the thread starts from `seed` (a saved conversation). Returns DONE
        or BUDGET; the cost adds up over the thread's turns."""
        config: Any = {"configurable": {"thread_id": thread_id}, "recursion_limit": sys.maxsize}
        before = self.graph.get_state(config).values
        history = before.get("messages") or list(seed or [])
        state: _State = {"messages": [*history, *new], "spent": before.get("spent", 0.0), "next": "model"}
        out = self.graph.invoke(state, config=config)
        self.messages, self.spent = out["messages"], out["spent"]
        return out["next"]

    @staticmethod
    def _route(state: _State) -> str:
        return state["next"] if state["next"] in ("model", "tools") else END

    def _model(self, state: _State) -> dict:
        turn = sum(m["role"] == "assistant" for m in state["messages"]) + 1
        msg, usage = call(
            self.client,
            self.config.model,
            self._expand(state["messages"]),
            self.record,
            on_text=self.on_text,
            system=self.system,
            tools=self.toolbox.tools,
            thinking=THINKING,
            output_config={"effort": self.config.effort},
            cache_control={"type": "ephemeral"},
        )
        messages = [*state["messages"], {"role": "assistant", "content": [dump_block(b) for b in msg.content]}]
        spent = state["spent"] + usage.cost_usd
        if spent > self.config.budget_usd:
            nxt = BUDGET
        elif msg.stop_reason == "tool_use":
            nxt = "tools"
        elif msg.stop_reason == "end_turn":
            missing = self.toolbox.unfinished()
            nxt = DONE if missing is None else "model"
            if missing is not None:
                messages.append({"role": "user", "content": missing})
        else:
            raise RuntimeError(f"turn {turn}: the model stopped on {msg.stop_reason}")
        self.messages, self.spent = messages, spent  # what the step can save if a later turn fails
        return {"messages": messages, "spent": spent, "next": nxt}

    def _tools(self, state: _State) -> dict:
        results = []
        for b in state["messages"][-1]["content"]:
            if b["type"] != "tool_use":
                continue
            try:
                out, err = self.toolbox.run(b["name"], b["input"]), False
            except Exception as e:
                out, err = f"Error: {e}", True
            content = [{"type": "text", "text": out}] if isinstance(out, str) else out
            if self.on_tool_call is not None:
                said = "\n".join(c["text"] for c in content if c.get("type") == "text")
                self.on_tool_call(ToolCall(tool=b["name"], input=b["input"], output=said, is_error=err))
            content = [self._stash(b["id"], k, c) for k, c in enumerate(content)]
            results.append({"type": "tool_result", "tool_use_id": b["id"], "content": content, "is_error": err})
        messages = [*state["messages"], {"role": "user", "content": results}]
        self.messages = messages
        done = self.stop_when_done and self.toolbox.unfinished() is None
        return {"messages": messages, "next": DONE if done else "model"}

    def _stash(self, owner: str, k: int, block: dict) -> dict:
        if block.get("type") != "image":
            return block
        ref = f"{owner}#{k}"
        self.images[ref] = block
        return {"type": "image_ref", "ref": ref}

    def _expand(self, messages: list[dict]) -> list[dict]:
        """The conversation as sent: image references replaced by the image blocks."""

        def block(b: dict) -> dict:
            if b.get("type") == "image_ref":
                return self.images[b["ref"]]
            if b.get("type") == "tool_result":
                return {**b, "content": [block(c) for c in b["content"]]}
            return b

        return [
            {**m, "content": [block(b) for b in m["content"]]} if isinstance(m["content"], list) else m
            for m in messages
        ]
