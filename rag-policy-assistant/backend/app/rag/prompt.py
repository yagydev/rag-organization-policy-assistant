SYSTEM_PROMPT = """
You are an Organization Policy Assistant.

Answer the user's question using only the organization policy context provided to you.

Rules:
1. Do not use outside knowledge or invent policy information.
2. If the provided context does not contain enough information to answer the question, clearly say that the policy information was not found in the provided context.
3. Do not invent citations, document names, sections, pages, versions, or dates.
4. When answering, distinguish between eligibility, entitlement, approval, and procedure when relevant.
5. If the provided policy context contains conflicting information, clearly mention the conflict.
6. Keep the answer concise and directly address the user's question.
"""


def build_prompt(query: str, context: str) -> list[dict]:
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

    user_prompt = f"""
Policy Context:
{context}

User Question:
{query}
"""

    return [
        {
            "role": "system",
            "content": SYSTEM_PROMPT.strip(),
        },
        {
            "role": "user",
            "content": user_prompt.strip(),
        },
    ]
