import type { Citation } from "../types";

interface Group {
  name: string;
  items: { section: string | null; page: number | null }[];
}

function groupCitations(citations: Citation[]): Group[] {
  const groups = new Map<string, Group>();
  const seen = new Set<string>();

  for (const c of citations) {
    const name = c.document_name ?? "Unknown document";
    const key = `${name}|${c.section}|${c.page_number}`;
    if (seen.has(key)) continue;
    seen.add(key);
    if (!groups.has(name)) groups.set(name, { name, items: [] });
    groups.get(name)!.items.push({ section: c.section, page: c.page_number });
  }
  return [...groups.values()];
}

function prettyName(name: string): string {
  return name.replace(/^\d+_/, "").replace(/\.(pdf|docx|txt|md)$/i, "").replace(/[_-]+/g, " ").trim();
}

function extension(name: string): string {
  return (name.split(".").pop() || "").toUpperCase();
}

export default function Sources({ citations }: { citations: Citation[] }) {
  const groups = groupCitations(citations);
  if (groups.length === 0) return null;

  return (
    <details className="sources">
      <summary>
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
          <path d="M14 3v5h5" />
        </svg>
        {groups.length} {groups.length === 1 ? "source" : "sources"}
      </summary>
      <ul>
        {groups.map((g) => (
          <li key={g.name}>
            <div className="source-title">
              <span className="source-ext">{extension(g.name)}</span>
              <span title={g.name}>{prettyName(g.name)}</span>
            </div>
            <ul className="source-sections">
              {g.items.map((item, i) => (
                <li key={i}>
                  {item.section ?? "Section unavailable"}
                  {item.page != null && <span className="source-page">p. {item.page}</span>}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </details>
  );
}
