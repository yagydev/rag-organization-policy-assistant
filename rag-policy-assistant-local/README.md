# Organization Policy Assistant — Local (Free)

Same RAG architecture as the Azure version, fully free:

| Component | Azure version | This version |
|---|---|---|
| Vector search | Azure AI Search | **ChromaDB** (local) |
| Embeddings | Azure OpenAI | **OpenAI API** (text-embedding-3-small) |
| Chat LLM | Azure OpenAI GPT-4o | **Groq** llama-3.3-70b (free tier) |
| Auth | Microsoft Entra ID | **Static API key** |
| Storage | Azure Blob | **Local folder** |
| **Cost** | ~$75/month | **$0** |

## Prerequisites

- Python 3.12+
- Node.js 22+
- OpenAI API key → https://platform.openai.com/api-keys (new account gets $5 free)
- Groq API key → https://console.groq.com (completely free, no card needed)

## Setup

### 1. Configure environment

```bash
cp .env.example .env
# Fill in OPENAI_API_KEY, GROQ_API_KEY, API_SECRET_KEY
```

### 2. Backend

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

uvicorn backend.app.main:app --reload
# → http://localhost:8000
```

### 3. Ingest a PDF

Drop your PDF into `data/raw/`, edit the metadata block at the bottom of `ingestion/indexing/uploader.py`, then:

```bash
python -m ingestion.indexing.uploader
```

Unchanged files are skipped, a changed file gets a new version, and search keeps the previous version until the new one is complete. `--status` shows what is published and any unfinished file. The run fails if any file fails. Files removed from `data/raw` stay searchable until you prune them: preview with `python -m ingestion.indexing.uploader --prune-preview`, then remove with `--prune`.

`python -m ingestion.indexing.worker` watches `data/raw`: it indexes changes, removes files that stay deleted (but not a mass disappearance), retries failures with backoff and keeps files that still fail as dead-letter entries (`--status`, `--retry-dead`).

Formats: PDF, Word, Excel, CSV, SQLite, HTML, text, Markdown and PNG/JPEG (on-device OCR, macOS only). Policy type and effective date come from `data/metadata.json` (`{"*kyc*": {"policy_type": "KYC", "effective_date": "2026-04-01"}}`) or `key: value` front matter; unknown dates stay empty.

Embeddings are saved after every batch, so a failed file resumes where it stopped. `INGESTION_TOKENS_PER_MINUTE` limits the pace.

Blue-green: `python -m ingestion.indexing.bluegreen build`, then `shadow on`, `canary 10`, `switch`, `rollback`, `retire`. While a candidate or previous collection exists, changes are written to it too.

To restrict files to a department, list filename patterns in `data/departments.json`, for example `{"Compliance": ["*kyc*"]}`, run ingestion, and add a limited code to `DEPARTMENT_ACCESS_CODES`. Unmatched files are `General`. `API_SECRET_KEY` reads everything. Search merges vector and keyword results.

ChromaDB creates a `chroma_db/` folder automatically — no setup needed.

### 4. Frontend

```bash
cd frontend
cp .env.example .env.local
# VITE_API_SECRET_KEY must match API_SECRET_KEY in root .env

npm install
npm run dev
# → http://localhost:5173
```

## Project Structure

```
rag-policy-assistant-local/
├── backend/
│   └── app/
│       ├── main.py                  # FastAPI — /health + /api/chat
│       ├── core/config.py           # settings from .env
│       ├── models/chat.py
│       ├── rag/
│       │   ├── retriever.py         # ChromaDB query → rerank → context
│       │   ├── reranker.py
│       │   ├── context_builder.py
│       │   ├── generator.py         # Groq LLM
│       │   ├── citation_builder.py
│       │   └── prompt.py
│       └── services/
│           ├── chroma_client.py     # ChromaDB persistent client
│           ├── retrieval.py         # vector search via ChromaDB
│           ├── openai_client.py     # embedding via OpenAI API
│           ├── groq_client.py       # chat completion via Groq
│           ├── authentication.py    # static API key check
│           └── security_headers.py
├── ingestion/
│   ├── processing/  pdf_loader, text_cleaner
│   ├── chunking/    policy_chunker (section-aware, 600 tokens)
│   ├── embeddings/  embedder (OpenAI, batched)
│   └── indexing/    uploader.py → ChromaDB upsert
├── frontend/src/
│   ├── App.tsx               # no MSAL, just API key
│   ├── services/chatApi.ts   # Bearer API_SECRET_KEY
│   └── components/           # ChatInput, ChatMessage, CitationList
├── data/raw/                 # drop PDFs here
└── chroma_db/                # auto-created by ChromaDB
```

## RAG Pipeline

```
User query
   │
   ▼
OpenAI embeddings (text-embedding-3-small)
   │
   ▼
ChromaDB cosine similarity search (top 20 candidates)
   │
   ▼
Reranker (sort by cosine score, keep top 5)
   │
   ▼
Context builder (structured text with source metadata)
   │
   ▼
Groq LLM (llama-3.3-70b) + system prompt
   │
   ▼
Answer + citations
```

## Evaluating answers

`scripts/evaluate.py` scores the same code path the Ask AI page uses (`study.respond`), so the numbers describe what users get.

```bash
python -m scripts.evaluate                      # search only: is the right source in the top 5? (no chat model)
python -m scripts.evaluate --answers            # full path: guard, search, draft, checks, source review
python -m scripts.evaluate --answers --tag hinglish
```

Copy `data/eval_questions.example.json` to `data/eval_questions.json` and edit it. A case lists the question, the file
patterns that count as the right source (`[]` when the documents cannot answer), and optionally the expected outcome,
facts the answer must contain, strings that must never appear (`forbid`, a leak), `scope` (`limited` reads only the
shared department), `hi` for Hinglish, and `tags`.

Every run is saved in `data/eval_runs/` and compared with the last complete run of the same kind. The script exits with
1 if a leak is found, a floor is missed (`data/eval_thresholds.json` can change them), a metric fell by more than 0.05, or
the run was incomplete because the provider rate-limited it. Question files and run history stay local (git-ignored).

## Cost breakdown

| Service | Free tier |
|---|---|
| Groq | 14,400 tokens/min, 1M tokens/day — plenty for demos |
| OpenAI embeddings | ~$0.02 per 1M tokens (text-embedding-3-small) |
| ChromaDB | Fully local, $0 |

Ingesting a 20-page PDF costs ~$0.001. Running 500 queries costs ~$0.01 in embeddings.
