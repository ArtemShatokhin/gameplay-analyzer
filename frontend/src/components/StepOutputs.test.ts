import { expect, test } from "vitest";
import { spread } from "./StepOutputs";

test("a strip shows as many key frames as fit, spread from the first to the last", () => {
  const frames = Array.from({ length: 1000 }, (_, i) => i);
  expect(spread(frames, 5)).toEqual([0, 250, 500, 749, 999]);
  expect(spread(frames, 1)).toEqual([0]);
  expect(spread([1, 2, 3], 5)).toEqual([1, 2, 3]);
});
