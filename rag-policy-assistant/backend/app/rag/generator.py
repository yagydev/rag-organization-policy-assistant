from backend.app.services.openai_client import generate_chat_completion
from backend.app.rag.prompt import build_prompt


def generate_answer(
    query: str,
    context: str,
) -> str:
    if not isinstance(query, str):
        raise TypeError("query must be a string")

    query = query.strip()

    if not query:
        raise ValueError("query cannot be empty or whitespace")

    if not isinstance(context, str):
        raise TypeError("context must be a string")

    context = context.strip()

    if not context:
        raise ValueError("context cannot be empty or whitespace")

    messages = build_prompt(
        query=query,
        context=context,
    )

    answer = generate_chat_completion(
        messages=messages,
        temperature=0.0,
    )

    if not answer:
        raise ValueError("answer generation returned an empty response")

    return answer
