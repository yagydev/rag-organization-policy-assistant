interface Citation {
  document_name: string | null;
  section: string | null;
  page_number: number | null;
  version: string | null;
}

interface CitationListProps {
  citations: Citation[];
}

function CitationList({ citations }: CitationListProps) {
  if (citations.length === 0) {
    return null;
  }

  return (
    <div className="citation-list">
      <h3>Sources</h3>

      {citations.map((citation, index) => (
        <div className="citation-item" key={index}>
          <div className="citation-document">
            {citation.document_name ?? "Unknown document"}
          </div>

          <div className="citation-details">
            {citation.section && <span>Section: {citation.section}</span>}
            {citation.page_number !== null && (
              <span>Page: {citation.page_number}</span>
            )}
            {citation.version && <span>Version: {citation.version}</span>}
          </div>
        </div>
      ))}
    </div>
  );
}

export default CitationList;
