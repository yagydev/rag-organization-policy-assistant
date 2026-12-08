from backend.app.services.groq_client import generate_chat_completion
from backend.app.rag.prompt import build_prompt


def generate_answer(query: str, context: str) -> str:
    messages = build_prompt(query=query, context=context)
    answer = generate_chat_completion(messages=messages, temperature=0.0)

    if not answer:
        raise ValueError("answer generation returned an empty response")

    return answer
