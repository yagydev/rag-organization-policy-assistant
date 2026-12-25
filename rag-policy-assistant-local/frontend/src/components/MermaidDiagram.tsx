import { useEffect, useState } from "react";

let counter = 0;

function pickTheme(): "dark" | "default" {
  const attr = document.documentElement.getAttribute("data-theme");
  if (attr) return attr === "light" ? "default" : "dark";
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "default";
}

export default function MermaidDiagram({ code }: { code: string }) {
  const [svg, setSvg] = useState("");
  const [failed, setFailed] = useState(false);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const mermaid = (await import("mermaid")).default;
        mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: pickTheme(), suppressErrorRendering: true });
        const { svg: out } = await mermaid.render(`mmd-${++counter}`, code);
        if (active) setSvg(out);
      } catch {
        if (active) setFailed(true);
      }
    })();
    return () => {
      active = false;
    };
  }, [code]);

  useEffect(() => {
    if (!expanded) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setExpanded(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [expanded]);

  if (failed) {
    return (
      <pre>
        <code>{code}</code>
      </pre>
    );
  }
  if (!svg) return <div className="diagram diagram-loading">Rendering diagram...</div>;

  return (
    <>
      <div className="diagram">
        <button type="button" className="btn btn-ghost btn-small diagram-expand" onClick={() => setExpanded(true)}>
          Expand
        </button>
        <div className="diagram-svg" dangerouslySetInnerHTML={{ __html: svg }} />
      </div>
      {expanded && (
        <div className="diagram-overlay" role="dialog" aria-label="Diagram" onClick={() => setExpanded(false)}>
          <button type="button" className="btn btn-small diagram-close" onClick={() => setExpanded(false)}>
            Close
          </button>
          <div className="diagram-overlay-body" onClick={(e) => e.stopPropagation()} dangerouslySetInnerHTML={{ __html: svg }} />
        </div>
      )}
    </>
  );
}
