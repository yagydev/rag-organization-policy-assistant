# Organization Policy Assistant

RAG-based chatbot that answers questions about organization policies using Azure AI Search (hybrid retrieval), Azure OpenAI, and Microsoft Entra ID authentication.

## Architecture

```
Frontend (React + MSAL)
       │  Bearer token
       ▼
Backend (FastAPI)
  ├── Authentication  ← validates Entra ID JWT
  └── /api/chat
       └── RAG pipeline
            ├── hybrid_retrieval  (keyword + vector via Azure AI Search)
            ├── result_normalizer
            ├── reranker          (score-based, swap for cross-encoder)
            ├── context_builder
            └── generator         (Azure OpenAI GPT-4o)

Ingestion (run offline)
  ├── pdf_loader → text_cleaner → policy_chunker
  ├── embedder   (Azure OpenAI text-embedding-3-large, 3072-dim)
  └── uploader   → Azure AI Search index
```

## Prerequisites

- Python 3.12+
- Node.js 22+
- Azure subscription with:
  - Azure AI Search (Basic tier or above for vector search)
  - Azure OpenAI with `text-embedding-3-large` and `gpt-4o` deployments
  - Microsoft Entra ID app registrations (backend API + frontend SPA)
  - Azure Storage (optional, for blob-based ingestion)

## Setup

### 1. Clone & configure environment

```bash
cp .env.example .env
# Fill in all Azure resource values in .env
```

### 2. Backend

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

uvicorn backend.app.main:app --reload
# → http://localhost:8000
```

### 3. Create the Azure AI Search index

```bash
python -m ingestion.indexing.index
```

### 4. Ingest a PDF policy document

Place your PDF in `data/raw/`, then:

```bash
# Edit the metadata block at the bottom of ingestion/indexing/uploader.py
# to match your document, then run:
python -m ingestion.indexing.uploader
```

### 5. Frontend

```bash
cd frontend
cp .env.example .env.local
# Fill in VITE_AZURE_CLIENT_ID, VITE_AZURE_TENANT_ID, VITE_AZURE_API_SCOPE

npm install
npm run dev
# → http://localhost:5173
```

## Project Structure

```
rag-policy-assistant/
├── backend/
│   └── app/
│       ├── main.py              # FastAPI app, /health + /api/chat
│       ├── core/
│       │   ├── config.py        # pydantic-settings (reads .env)
│       │   └── logging_config.py
│       ├── models/
│       │   ├── chat.py          # ChatRequest schema
│       │   └── source.py
│       ├── rag/
│       │   ├── retriever.py     # orchestrates the full pipeline
│       │   ├── reranker.py      # score-based (pluggable)
│       │   ├── context_builder.py
│       │   ├── generator.py
│       │   ├── citation_builder.py
│       │   └── prompt.py
│       └── services/
│           ├── hybrid_retrieval.py
│           ├── vector_retrieval.py
│           ├── keyword_retrieval.py
│           ├── query_embedding.py
│           ├── result_normalizer.py
│           ├── openai_client.py
│           ├── search_client.py
│           ├── authentication.py  # Entra ID JWT validation
│           ├── authorization.py
│           └── security_headers.py
├── ingestion/
│   ├── processing/
│   │   ├── pdf_loader.py
│   │   ├── text_cleaner.py
│   │   └── metadata_extractor.py
│   ├── chunking/
│   │   └── policy_chunker.py    # section-aware chunker (600 tokens, 80 overlap)
│   ├── embeddings/
│   │   └── embedder.py
│   └── indexing/
│       ├── index.py             # creates/updates the AI Search index
│       ├── uploader.py          # end-to-end ingest + upload
│       └── search.py
├── frontend/
│   └── src/
│       ├── authConfig.ts        # MSAL config
│       ├── main.tsx
│       ├── App.tsx
│       ├── components/
│       │   ├── ChatInput.tsx
│       │   ├── ChatMessage.tsx
│       │   ├── CitationList.tsx
│       │   └── LoginPage.tsx
│       └── services/
│           └── chatApi.ts
├── data/raw/                    # drop PDF policies here
├── .env.example                 # backend env template
├── requirements.txt
└── docker-compose.yml
```

## Microsoft Entra ID Setup

You need **two** app registrations:

**Backend API app**
- Expose an API: scope `access_as_user`
- Note the Application (client) ID → `AZURE_AD_CLIENT_ID` / `VITE_AZURE_API_SCOPE`

**Frontend SPA app**
- Platform: Single-page application, redirect URI `http://localhost:5173`
- API permissions: grant the `access_as_user` scope from the backend app
- Note the Application (client) ID → `VITE_AZURE_CLIENT_ID`

## Authentication flow

The frontend acquires a Bearer token from Entra ID and sends it with every `/api/chat` request. The backend validates the JWT (issuer, audience, `RS256`, scope), extracts the user identity, and processes the request.

## Docker

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env.local
# fill in both files

docker compose up --build
```
