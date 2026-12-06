import axios from "axios";

export const api = axios.create({ baseURL: "/api/v1" });

export interface Scan {
  id: string;
  url: string;
  status: string;
  max_depth: number;
  max_pages: number;
  stats: Record<string, any>;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface PageInfo {
  id: string;
  url: string;
  depth: number;
  status: string;
  violations_count: number;
  text_length: number;
  skipped_reason?: string | null;
}

export interface ScanDetail extends Scan {
  pages: PageInfo[];
}

export interface Violation {
  id: string;
  word: string;
  normal_form: string;
  violation_type: string;
  confidence: number;
  norm_ref?: string | null;
  context: string;
  page_url?: string | null;
}

export interface TextFinding {
  word: string;
  normal_form: string;
  violation_type: string;
  confidence: number;
  norm_ref?: string | null;
  context: string;
}

export interface CheckTextResponse {
  findings: TextFinding[];
  total_tokens: number;
  findings_count: number;
}

export interface ExceptionEntry {
  id: string;
  word: string;
}

export interface DictInfo {
  name: string;
  version: string;
  source: string;
  word_count: number;
}

export interface DictionariesResponse {
  dictionaries: DictInfo[];
  lexicon_total: number;
}

export async function startScan(url: string, max_pages = 50, max_depth = 2) {
  const { data } = await api.post<Scan>("/scans", { url, max_pages, max_depth });
  return data;
}

export async function listScans() {
  const { data } = await api.get<Scan[]>("/scans");
  return data;
}

export async function getScan(id: string) {
  const { data } = await api.get<ScanDetail>(`/scans/${id}`);
  return data;
}

export async function pauseScan(id: string) {
  const { data } = await api.post(`/scans/${id}/pause`);
  return data;
}

export async function resumeScan(id: string) {
  const { data } = await api.post(`/scans/${id}/resume`);
  return data;
}

export async function stopScan(id: string) {
  const { data } = await api.post(`/scans/${id}/stop`);
  return data;
}

export async function deleteScan(id: string) {
  await api.delete(`/scans/${id}`);
}

export async function scanViolations(id: string) {
  const { data } = await api.get<Violation[]>(`/scans/${id}/violations`);
  return data;
}

export async function scanGrouped(id: string) {
  const { data } = await api.get<any[]>(`/scans/${id}/grouped`);
  return data;
}

export async function checkText(text: string) {
  const { data } = await api.post<CheckTextResponse>("/check_text", { text });
  return data;
}

export async function uploadFile(file: File) {
  const fd = new FormData();
  fd.append("file", file);
  const { data } = await api.post<CheckTextResponse>("/check_text/upload", fd);
  return data;
}

export async function listExceptions() {
  const { data } = await api.get<ExceptionEntry[]>("/references/exceptions");
  return data;
}

export async function addException(word: string) {
  const { data } = await api.post<ExceptionEntry>("/references/exceptions", { word });
  return data;
}

export async function deleteException(id: string) {
  await api.delete(`/references/exceptions/${id}`);
}

export async function listDictionaries() {
  const { data } = await api.get<DictionariesResponse>("/dictionaries");
  return data;
}

export async function reloadDictionaries() {
  const { data } = await api.post("/dictionaries/reload");
  return data;
}

export function exportScanUrl(id: string, format: "xlsx" | "pdf") {
  return `/api/v1/scans/${id}/export?format=${format}`;
}

export function openScanStream(id: string, onEvent: (e: any) => void) {
  const es = new EventSource(`/api/v1/scans/${id}/stream`);
  es.onmessage = (ev) => {
    try { onEvent(JSON.parse(ev.data)); } catch { /* ignore */ }
  };
  es.onerror = () => es.close();
  return es;
}
