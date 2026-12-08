import logging
import time

from groq import Groq

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

groq_client = Groq(api_key=settings.groq_api_key)


def generate_chat_completion(
    messages: list[dict],
    temperature: float = 0.0,
) -> str:
    if not messages:
        raise ValueError("messages cannot be empty")

    try:
        start_time = time.perf_counter()

        logger.info("Groq generation started")

        response = groq_client.chat.completions.create(
            model=settings.groq_chat_model,
            messages=messages,
            temperature=temperature,
        )

        content = response.choices[0].message.content

        if not content:
            raise ValueError("Groq returned an empty response")

        latency = time.perf_counter() - start_time
        logger.info("Groq generation completed in %.3f seconds", latency)

        return content

    except ValueError:
        raise

    except Exception as exc:
        logger.exception("Groq generation failed")
        raise RuntimeError("Unable to generate an answer at this time.") from exc
