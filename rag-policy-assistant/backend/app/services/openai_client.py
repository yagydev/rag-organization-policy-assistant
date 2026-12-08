import logging
import time

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from openai import AzureOpenAI

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

credential = DefaultAzureCredential()

token_provider = get_bearer_token_provider(
    credential,
    "https://cognitiveservices.azure.com/.default",
)

openai_client = AzureOpenAI(
    azure_endpoint=settings.azure_openai_endpoint,
    azure_ad_token_provider=token_provider,
    api_version=settings.azure_openai_api_version,
)


def generate_chat_completion(
    messages: list[dict],
    temperature: float = 0.0,
) -> str:
    if not messages:
        raise ValueError("messages cannot be empty")

    try:
        start_time = time.perf_counter()

        logger.info("Azure OpenAI generation started")

        response = openai_client.chat.completions.create(
            model=settings.azure_openai_chat_deployment,
            messages=messages,
            temperature=temperature,
        )

        content = response.choices[0].message.content

        if not content:
            raise ValueError("chat model returned an empty response")

        latency = time.perf_counter() - start_time

        logger.info(
            "Azure OpenAI generation completed in %.3f seconds",
            latency,
        )

        return content

    except ValueError:
        raise

    except Exception as exc:
        logger.exception("Azure OpenAI generation failed")
        raise RuntimeError(
            "Unable to generate an answer at this time."
        ) from exc
