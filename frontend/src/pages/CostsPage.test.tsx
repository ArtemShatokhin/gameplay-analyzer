import { fireEvent, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { mockApi, renderWithQueries } from "../test/helpers";
import { CostsPage } from "./CostsPage";

const plugins = {
  slots: ["sampling", "analysis"],
  stages: { preprocessing: ["sampling"], analysis: ["analysis"] },
  plugins: {},
  defaults: {},
  steps: {
    sampling: {
      title: "Picking key frames",
      description: "",
      outputs: ["frames"],
    },
    analysis: {
      title: "Analysing for each role",
      description: "",
      outputs: ["findings"],
    },
  },
};
const finished = {
  job_id: "j1",
  status: "succeeded",
  created_at: "2026-12-10T10:00:00Z",
  video_id: "v1",
  filename: "clash day 1.mp4",
  duration: 3600,
  game_id: "g1",
  game_name: "Clash of Clans",
  cost_usd: 1.5,
  cost_per_hour_usd: 1.5,
  chat_usd: 0.32,
  steps: { sampling: 0.1, analysis: 1.4 },
  models: [
    {
      model: "claude-sonnet",
      requests: 42,
      input_tokens: 120000,
      output_tokens: 9000,
      cache_creation_input_tokens: 30000,
      cache_read_input_tokens: 400000,
      cost_usd: 1.4,
    },
  ],
};
const failed = {
  ...finished,
  job_id: "j2",
  status: "failed",
  filename: "loose clip.mp4",
  game_id: null,
  game_name: null,
  cost_usd: 0.25,
  cost_per_hour_usd: null,
  chat_usd: 0,
  steps: { sampling: 0.25 },
  models: [],
};

test("costs show the cost per hour of video, what was spent, the average per step and each run", async () => {
  mockApi({
    "GET /api/plugins": plugins,
    "GET /api/costs": {
      total_usd: 1.75,
      chat_usd: 0.32,
      hours: 1,
      cost_per_hour_usd: 1.5,
      per_step: { sampling: 0.1, analysis: 1.4 },
      runs: [failed, finished],
    },
  });
  renderWithQueries(<CostsPage />);

  const totals = await screen.findByRole("region", { name: "Totals" });
  expect(within(totals).getByText("$1.50")).toBeTruthy();
  expect(within(totals).getByText(/from 1 hour of finished live runs/)).toBeTruthy();
  expect(within(totals).getByText("$1.75")).toBeTruthy();
  expect(within(totals).getByText("Spent on chat").nextSibling?.textContent).toBe("$0.32");

  const perStep = screen.getByRole("table", { name: "Per step" });
  const rows = within(perStep).getAllByRole("row").slice(1);
  expect(rows.map((r) => r.textContent)).toEqual(["Picking key frames$0.10", "Analysing for each role$1.40"]);

  const runs = screen.getByRole("table", { name: "Runs" });
  expect(
    within(runs)
      .getByRole("link", { name: /loose clip/ })
      .getAttribute("href"),
  ).toBe("#/runs/j2");
  expect(within(runs).getByText("Failed")).toBeTruthy();
  expect(within(runs).getByText("Not counted")).toBeTruthy();
  expect(within(runs).getByRole("link", { name: "Clash of Clans" }).getAttribute("href")).toBe("#/games/g1");

  fireEvent.click(
    within(runs).getByRole("button", {
      name: "Show the steps and models for clash day 1.mp4",
    }),
  );
  const steps = within(runs).getByRole("region", {
    name: "Steps of clash day 1.mp4",
  });
  expect(within(steps).getByText("Analysing for each role").nextSibling?.textContent).toBe("$1.40");
  const models = within(runs).getByRole("region", {
    name: "Models of clash day 1.mp4",
  });
  expect(
    within(models).getByRole("row", { name: /claude-sonnet/ }).textContent,
    // Token counts are grouped the reader's way ("120,000" or "120 000").
  ).toMatch(/^claude-sonnet42120.0009.00030.000400.000\$1\.40$/);

  fireEvent.click(
    within(runs).getByRole("button", {
      name: "Show the steps and models for loose clip.mp4",
    }),
  );
  expect(within(runs).getByText("No model calls: this run’s steps didn’t call a model.")).toBeTruthy();
});

test("before any run, costs say so", async () => {
  mockApi({
    "GET /api/plugins": plugins,
    "GET /api/costs": {
      total_usd: 0,
      chat_usd: 0,
      hours: 0,
      cost_per_hour_usd: null,
      per_step: {},
      runs: [],
    },
  });
  renderWithQueries(<CostsPage />);
  expect(await screen.findByText("No runs yet.")).toBeTruthy();
  expect(screen.getByText("None yet")).toBeTruthy();
  expect(screen.queryByRole("table", { name: "Per step" })).toBeNull();
});
