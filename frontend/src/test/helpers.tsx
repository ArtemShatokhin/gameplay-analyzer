import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, vi } from "vitest";

// jsdom has no modal dialogs: opening one marks it open, closing it fires `close` as a browser does.
HTMLDialogElement.prototype.showModal = function () {
  this.setAttribute("open", "");
};
HTMLDialogElement.prototype.close = function () {
  this.removeAttribute("open");
  this.dispatchEvent(new Event("close"));
};

// jsdom can't make URLs for picked files.
URL.createObjectURL ??= (file: Blob) => `blob:${file instanceof File ? file.name : "file"}`;
URL.revokeObjectURL ??= () => {};

type Answer = unknown | ((request: Request) => unknown);

/** Answers the UI's API calls from a table keyed "METHOD /api/path" (with the query string to match it exactly), as
 *  JSON unless the answer is a Response. Anything else gets a 404. Returns the mock to read the calls from. */
export function mockApi(responses: Record<string, Answer>) {
  const fetchMock = vi.fn(async (request: Request) => {
    const url = new URL(request.url);
    const key = [`${request.method} ${url.pathname}${url.search}`, `${request.method} ${url.pathname}`].find(
      (k) => k in responses,
    );
    const answer = key === undefined ? { detail: "not found" } : responses[key];
    const data = typeof answer === "function" ? await answer(request) : answer;
    // A Response is sent as it is: a streamed answer, say.
    if (data instanceof Response) return data;
    return new Response(JSON.stringify(data), {
      status: key === undefined ? 404 : 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

/** The requests the UI sent with this method and path. */
export const sent = (fetchMock: ReturnType<typeof mockApi>, method: string, path: string) =>
  fetchMock.mock.calls
    .map(([r]) => r as Request)
    .filter((r) => r.method === method && new URL(r.url).pathname === path);

export function renderWithQueries(ui: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

/** Stands in for the browser's XMLHttpRequest so a test can move an upload's progress and finish it. */
export class FakeUpload {
  static last?: FakeUpload;
  method = "";
  url = "";
  body: unknown;
  status = 0;
  upload: { onprogress?: (e: { lengthComputable: boolean; loaded: number; total: number }) => void } = {};
  onload?: () => void;
  onerror?: () => void;
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  send(body: unknown) {
    this.body = body;
    FakeUpload.last = this;
  }
  progress(fraction: number) {
    this.upload.onprogress?.({ lengthComputable: true, loaded: fraction * 100, total: 100 });
  }
  finish(status: number) {
    this.status = status;
    this.onload?.();
  }
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  FakeUpload.last = undefined;
  window.location.hash = "";
});
