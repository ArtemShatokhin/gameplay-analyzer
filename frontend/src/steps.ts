import { useQuery } from "@tanstack/react-query";
import { queries } from "./api/queries";
import { words } from "./format";

/** Each step's plain title ("Picking key frames") from the plugins route; the step's slot as words until that loads. */
export function useStepTitle(): (slot: string) => string {
  const plugins = useQuery(queries.plugins());
  return (slot) => plugins.data?.steps?.[slot]?.title ?? words(slot);
}
