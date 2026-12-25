import logging
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.app.core.config import settings
from backend.app.core.logging_config import configure_logging
from backend.app.models.chat import ChatRequest
from backend.app.rag.citation_builder import build_citations
from backend.app.rag.generator import generate_answer
from backend.app.rag.retriever import retrieve_context
from backend.app.services.authentication import AuthenticatedUser, get_current_user
from backend.app.services.rate_limiter import enforce_rate_limit
from backend.app.services.observability import RequestIdMiddleware, metrics
from backend.app.services.security_headers import SecurityHeadersMiddleware
from backend.app.study import router as study_router

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Organization Policy Assistant (Local)",
    description="RAG-based policy assistant — ChromaDB + Groq, no Azure required",
    version="1.0.0",
)

configure_logging()
app.include_router(study_router)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Study-Key"],
)


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.get("/api/auth/check")
def auth_check(
    _: Annotated[None, Depends(enforce_rate_limit)],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
):
    return {"ok": True}


@app.get("/api/metrics")
def read_metrics(current_user: Annotated[AuthenticatedUser, Depends(get_current_user)]):
    """Counters since start-up. Only the full-access code (or local open mode) may read them."""
    if current_user.departments is not None:
        raise HTTPException(status_code=403, detail="Full access is needed to read metrics.")
    return metrics.snapshot()


@app.post("/api/chat")
def chat(
    request: ChatRequest,
    _: Annotated[None, Depends(enforce_rate_limit)],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
):
    try:
        result = retrieve_context(
            query=request.query,
            top_k=5,
            retrieval_k=20,
            departments=current_user.departments,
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
        raise HTTPException(status_code=400, detail=str(exc))

    except Exception:
        logger.exception("Unexpected error while processing chat request")
        raise HTTPException(
            status_code=500,
            detail="An internal error occurred while processing the request.",
        )
