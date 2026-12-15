import type { Scan, RenderMode } from "@/api";

export const ACTIVE_STATUSES = ["queued", "running", "paused", "pause_requested", "stop_requested"];

export const renderModes: Record<RenderMode, string> = {
  standard: "Стандартный",
  fast: "Быстрый (HTTP)",
  full: "Полный (браузер)",
};

export function reportStatus(scan: Scan) {
  return (scan.status === "completed" || scan.status === "partial") && scan.stats?.pages_analyzed === 0
    ? "failed" : scan.status;
}

export function isPossibleName(type: string) {
  return type === "possible_name" || type === "possible_trademark";
}

export function confidenceThreshold(value: string): number {
  return value === "all" ? 0 : Number(value);
}
