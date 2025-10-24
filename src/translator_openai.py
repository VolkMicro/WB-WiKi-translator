<<<<<<< HEAD
import time
from typing import Iterable, List

from openai import OpenAI

DEFAULT_MODEL = "gpt-4o"
MAX_CHARS_PER_REQUEST = 2600
MAX_TRANSLATE_RETRIES = 3
RETRY_BACKOFF = 2.0


def _chunk_text(text: str, max_chars: int = MAX_CHARS_PER_REQUEST) -> Iterable[str]:
    """Split text into chunks that respect the character limit."""
    if len(text) <= max_chars:
        yield text
        return

    current: List[str] = []
    current_len = 0
    for line in text.splitlines(keepends=True):
        line_len = len(line)
        if current and current_len + line_len > max_chars:
            yield "".join(current)
            current = []
            current_len = 0

        if line_len > max_chars:
            # Fallback: hard split long lines
            start = 0
            while start < line_len:
                end = start + max_chars
                segment = line[start:end]
                current.append(segment)
                current_len += len(segment)
                if current_len >= max_chars:
                    yield "".join(current)
                    current = []
                    current_len = 0
                start = end
            continue

        current.append(line)
        current_len += line_len

    if current:
        yield "".join(current)


def translate_text(
    client: OpenAI,
    text: str,
    *,
    model: str = DEFAULT_MODEL,
    source_language: str = "Russian",
    target_language: str = "English",
    temperature: float = 0.2,
) -> str:
    """Translate text via OpenAI chat completions with basic chunking."""
    if not text.strip():
        return ""

    translated_chunks: List[str] = []
    system_prompt = (
        "You are a professional technical translator. "
        f"Translate from {source_language} to {target_language} while preserving wiki markup, "
        "templates, HTML tags, links, headings, code blocks, and formatting. "
        "Do not add explanations or comments, return only translated content."
    )

    for idx, chunk in enumerate(_chunk_text(text)):
        trailing_newlines = len(chunk) - len(chunk.rstrip("\n"))
        attempt = 0
        while True:
            attempt += 1
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": (
                                "Translate the following wiki markup snippet. "
                                "Keep the markup unchanged and translate only the natural language text.\n\n"
                                f"{chunk}"
                            ),
                        },
                    ],
                    temperature=temperature,
                )
                translated = response.choices[0].message.content or ""
                if trailing_newlines:
                    translated = translated.rstrip("\n") + ("\n" * trailing_newlines)
                translated_chunks.append(translated)
                break
            except Exception as exc:  # noqa: BLE001 - bubble after retries
                if attempt >= MAX_TRANSLATE_RETRIES:
                    raise
                sleep_for = RETRY_BACKOFF * attempt
                print(
                    f"[OpenAITranslator] Chunk {idx + 1} failed ({exc}); retrying in {sleep_for:.1f}s "
                    f"[{attempt}/{MAX_TRANSLATE_RETRIES}]"
                )
                time.sleep(sleep_for)

    return "".join(translated_chunks)
=======
from openai import OpenAI

def translate_text(client: OpenAI, text: str) -> str:
    if not text.strip():
        return ""
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": "Translate from Russian to English preserving wiki markup."},
            {"role": "user", "content": text}
        ],
        temperature=0.2
    )
    return response.choices[0].message.content.strip()
>>>>>>> ecb36f6bdcb33cfd5c406aeb8dd23abdf2b632a6
