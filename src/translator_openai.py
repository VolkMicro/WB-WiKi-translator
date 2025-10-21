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
