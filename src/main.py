import json, time
from openai import OpenAI
from mediawiki_api import WikiAPI
from translator_openai import translate_text

with open("config/settings.json") as f:
    cfg = json.load(f)

wiki = WikiAPI(cfg["wiki"]["api_url"], cfg["wiki"]["user"], cfg["wiki"]["password"])
client = OpenAI(api_key=cfg["openai"]["api_key"])

wiki.login()
csrf = wiki.get_csrf()

titles = ["Сборка_U-Boot"]  # пока одна тестовая страница
for title in titles:
    text = wiki.get_page(title)
    if not text:
        print(f"⚠️ Empty: {title}")
        continue
    print(f"🌐 Translating {title}...")
    text_en = translate_text(client, text)
    wiki.save_page(f"{title}/en", text_en, csrf, "Auto translated via OpenAI")
    time.sleep(cfg["options"]["sleep_seconds"])
