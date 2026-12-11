import { expect, test } from "vitest";
import { describe } from "./Activity";

const verdict = (output: string) =>
  describe({ tool: "verdict", input: { verdict: "wrong", reason: "The frame shows the shop", moved_t: 25 }, output }, {});

test("a proof check verdict names its finding when the row's output does", () => {
  expect(verdict("Saved the verdict on finding #3.")).toEqual({
    text: "Finding #3: proof disputed, proof moved to 0:25",
    detail: "The frame shows the shop",
  });
  expect(verdict("Saved.").text).toBe("Proof disputed, proof moved to 0:25");
});
