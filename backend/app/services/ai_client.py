from openai import AsyncOpenAI
from app.core.config import settings


def get_chat_client() -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
    )


def get_embedding_client() -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=settings.embedding_api_key,
        base_url=settings.embedding_base_url,
    )


async def chat_completion(
    messages: list[dict],
    temperature: float = 0.3,
    response_format: dict | None = None,
) -> str:
    client = get_chat_client()
    kwargs = {
        "model": settings.deepseek_model,
        "messages": messages,
        "temperature": temperature,
    }
    if response_format:
        kwargs["response_format"] = response_format
    resp = await client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content or ""


async def chat_stream(messages: list[dict], temperature: float = 0.3):
    client = get_chat_client()
    stream = await client.chat.completions.create(
        model=settings.deepseek_model,
        messages=messages,
        temperature=temperature,
        stream=True,
    )
    async for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta


async def embed_texts(texts: list[str]) -> list[list[float]]:
    client = get_embedding_client()
    resp = await client.embeddings.create(model=settings.embedding_model, input=texts)
    return [item.embedding for item in resp.data]
