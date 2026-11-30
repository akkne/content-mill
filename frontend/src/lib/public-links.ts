import "server-only";
import { notFound, redirect } from "next/navigation";
import { getTranslator } from "./server-language";
import { projectRequest } from "./projects";

type Kind = "project" | "video" | "node" | "owner";
type Pair = { id: string; code: string; project?: string };
type Groups = Partial<Record<Kind, string[]>>;
type Query = Record<string, string | string[] | undefined>;

// Lists are resolved in batches so a project tree or report needs no per-row requests.
export async function publicLinks(groups: Groups) {
  const result: Record<Kind, Record<string, Pair>> = { project: {}, video: {}, node: {}, owner: {} };
  const entries = Object.entries(groups).map(([kind, ids]) => [kind, [...new Set(ids)]] as const);
  const size = Math.max(0, ...entries.map(([, ids]) => ids.length));
  for (let offset = 0; offset < size; offset += 1000) {
    const batch = Object.fromEntries(entries.map(([kind, ids]) => [kind, ids.slice(offset, offset + 1000)]));
    const response = await projectRequest("/api/v1/public-links", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(batch),
    });
    if (!response.ok) {
      const t = await getTranslator();
      throw new Error(t("Не удалось открыть ссылку.", "Could not resolve the link."));
    }
    const rows: Partial<Record<Kind, Pair[]>> = await response.json();
    for (const kind of Object.keys(rows) as Kind[]) {
      for (const pair of rows[kind]!) {
        result[kind][pair.id] = result[kind][pair.code] = pair;
      }
    }
  }
  return result;
}

const queryKinds: Record<string, Kind | undefined> = {
  folder: "node", montage: "node", node: "node", owner: "owner", project: "project", video: "video",
};

// Resolve only declared object slots. Search text, version numbers and unrelated
// query values pass through unchanged when upgrading an old bookmark.
export async function openPublicRoute<K extends Kind>(
  pattern: string, path: Record<K, string>, query: Query = {}, queryKeys: string[] = [],
) {
  const groups: Groups = {};
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    for (const item of Array.isArray(value) ? value : value === undefined ? [] : [value]) {
      search.append(key, item);
      const kind = queryKeys.includes(key) && queryKinds[key];
      if (kind && item) (groups[kind] ??= []).push(item);
    }
  }
  for (const kind of Object.keys(path) as K[]) groups[kind] = [...(groups[kind] ?? []), path[kind]];
  const links = await publicLinks(groups);
  let canonical = pattern;
  let changed = false;
  const ids: Record<string, string | undefined> = {};
  function resolve(kind: Kind, value: string) {
    const key = value.toLowerCase();
    const pair = Object.hasOwn(links[kind], key) ? links[kind][key] : undefined;
    if (!pair) notFound();
    if (value !== pair.code) changed = true;
    return pair;
  }
  for (const kind of Object.keys(path) as K[]) {
    const pair = resolve(kind, path[kind]!);
    ids[kind] = pair.id;
    canonical = canonical.replace(`[${kind}]`, pair.code);
  }
  const canonicalSearch = new URLSearchParams();
  for (const [key, value] of search) {
    const kind = queryKeys.includes(key) && queryKinds[key];
    if (kind && value) {
      const pair = resolve(kind, value);
      ids[key] = pair.id;
      canonicalSearch.append(key, pair.code);
    } else canonicalSearch.append(key, value);
  }
  if (changed) redirect(canonical + (canonicalSearch.size ? "?" + canonicalSearch : ""));
  return ids as Record<K, string> & Record<string, string | undefined>;
}
