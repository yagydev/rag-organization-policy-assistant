import logging

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.app.models.chat import ChatRequest
from backend.app.rag.retriever import retrieve_context
from backend.app.rag.generator import generate_answer
from backend.app.rag.citation_builder import build_citations
from backend.app.services.security_headers import SecurityHeadersMiddleware
from backend.app.services.authentication import AuthenticatedUser, get_current_user
from backend.app.core.logging_config import configure_logging

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Organization Policy Assistant",
    description="Backend API for the Enterprise Organization Policy Assistant",
    version="1.0.0",
)

configure_logging()

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.post("/api/chat")
def chat(
    request: ChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    try:
        result = retrieve_context(
            query=request.query,
            top_k=5,
            retrieval_k=20,
        )

        answer = generate_answer(
            query=result["query"],
            context=result["context"],
        )

        citations = build_citations(result["results"])

        return {
            "query": result["query"],
            "answer": answer,
            "citations": citations,
            "results": result["results"],
            "context": result["context"],
        }

    except ValueError as exc:
        logger.warning("Invalid chat request: %s", exc)
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    except Exception:
        logger.exception("Unexpected error while processing chat request")
        raise HTTPException(
            status_code=500,
            detail="An internal error occurred while processing the request.",
        )
