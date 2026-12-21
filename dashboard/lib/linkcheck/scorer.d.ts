// Types for the extension's scorer, copied byte for byte by extension/build_rules.py.
export type ScoreResult = { domain: string; score: number; reasons: string[]; official: boolean };
export const FLAG_THRESHOLD: number;
export const DANGER_THRESHOLD: number;
export function normalize(domain: string): string;
export function scoreDomain(raw: string): ScoreResult;
export function verdict(result: ScoreResult): "official" | "danger" | "caution" | "none";
export function explain(reason: string): string;
