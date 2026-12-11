import createClient from "openapi-fetch";
import type { components, paths } from "./generated/schema";

export type Schemas = components["schemas"];
export type Job = Schemas["Job"];
export type StepRun = Schemas["StepRun"];
export type Video = Schemas["Video"];
/** A video with its latest run, as the recordings list gives it. */
export type Recording = Schemas["Recording"];
export type RunSummary = Schemas["RunSummary"];
export type Game = Schemas["Game"];
export type Finding = Schemas["StoredFinding"];
export type FrameRef = Schemas["FrameRef"];
/** A key frame with the step that picked it. */
export type KeyFrame = Schemas["KeyFrame"];
export type Section = Schemas["Section"];
export type RoleInfo = Schemas["RoleInfo"];
/** One tool call an agent made during a run. */
export type Activity = Schemas["Activity"];
export type RunCost = Schemas["RunCost"];
export type Conversation = Schemas["Conversation"];
export type ChatMessage = Schemas["ChatMessage"];
/** One event of a streamed answer: a piece of text, a finished tool call, then done or error. */
export type ChatEvent = Schemas["ChatEvent"];

// The UI calls /api on its own origin; nginx (compose) or Vite (development) forwards it to the API.
export const api = createClient<paths>({
  baseUrl: `${window.location.origin}/api`,
  fetch: (request) => globalThis.fetch(request),
});

type Result<T> = { data?: T; error?: unknown; response: Response };

/** An Error carrying the API's `detail` message. */
function failure(error: unknown, response: Response) {
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  return new Error(typeof detail === "string" ? detail : detail ? JSON.stringify(detail) : `HTTP ${response.status}`);
}

/** The response body, or an Error carrying the API's `detail` message. */
export async function body<T>(call: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await call;
  if (error !== undefined || data === undefined) throw failure(error, response);
  return data;
}

/** Resolves once the call succeeded, for answers with no body (204); else the same Error as `body`. */
export async function done(call: Promise<{ error?: unknown; response: Response }>): Promise<void> {
  const { error, response } = await call;
  if (!response.ok) throw failure(error, response);
}

/** Asks a question in a conversation and calls `onEvent` with each event of the answer as it streams in (server-sent
 *  events, one JSON event per `data:` line). It is a POST, so fetch reads the stream; EventSource only sends GET. */
export async function ask(conversationId: string, text: string, onEvent: (event: ChatEvent) => void) {
  const { data, error, response } = await api.POST("/conversations/{conversation_id}/messages", {
    params: { path: { conversation_id: conversationId } },
    body: { text },
    parseAs: "stream",
  });
  if (!data) throw failure(error, response);
  const reader = (data as ReadableStream<Uint8Array>).getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  const flush = (blocks: string[]) => {
    for (const line of blocks.flatMap((b) => b.split(/\r?\n/))) {
      if (line.startsWith("data:")) onEvent(JSON.parse(line.slice(5)) as ChatEvent);
    }
  };
  // Events end with a blank line; a piece of the stream can stop anywhere, so the unfinished event waits for the next.
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() ?? "";
    flush(blocks);
  }
  flush([buffer + decoder.decode()]);
}

// Frames and playback are addresses for <img> and <video>, so the browser requests them itself.
const videoPath = (videoId: string, rest: string) => `/api/videos/${encodeURIComponent(videoId)}/${rest}`;

export function frameUrl(videoId: string, t: number, size: "thumb" | "full" = "thumb"): string {
  return videoPath(videoId, `frame?t=${t}&size=${size}`);
}

/** The player's source: the API redirects each request to a fresh signed link to the bucket. */
export function playbackUrl(videoId: string): string {
  return videoPath(videoId, "playback");
}

/** A game's cover: its uploaded icon. The icon's storage key changes with each upload, so a new icon is not cached. */
export function gameIconUrl(game: Pick<Game, "id" | "icon_key">): string {
  return `/api/games/${encodeURIComponent(game.id)}/icon?v=${encodeURIComponent(game.icon_key ?? "")}`;
}

/** Uploads a recording straight to storage in three steps: ask for a signed link, send the file to it (with progress),
 *  then register the video under its game. The file never passes through the API. */
export async function uploadRecording(
  file: File,
  gameId: string | null,
  onProgress: (fraction: number) => void,
): Promise<Video> {
  const filename = file.name;
  const upload = await body(api.POST("/uploads", { body: { filename } }));
  await putFile(upload.upload_url, file, onProgress);
  return body(
    api.POST("/uploads/{upload_id}/complete", {
      params: { path: { upload_id: upload.id } },
      body: { filename, game_id: gameId },
    }),
  );
}

// fetch reports no upload progress, so the file goes up with XMLHttpRequest.
function putFile(url: string, file: File, onProgress: (fraction: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300
        ? resolve()
        : reject(new Error(`Storage refused the file (HTTP ${xhr.status}).`));
    xhr.onerror = () => reject(new Error("The upload stopped: the connection dropped."));
    xhr.send(file);
  });
}

/** The image types a game's icon can be (the API's list). */
export const ICON_TYPES = ["image/png", "image/jpeg", "image/webp", "image/gif"];

/** Replaces a game's icon (PNG, JPEG, WebP or GIF). */
export function setGameIcon(gameId: string, file: File): Promise<Game> {
  return body(
    api.PUT("/games/{game_id}/icon", {
      params: { path: { game_id: gameId } },
      // The generated type gives a file field as a string; the serializer sends the File itself.
      body: { file: file as unknown as string },
      bodySerializer: () => {
        const form = new FormData();
        form.append("file", file);
        return form;
      },
    }),
  );
}
