<<<<<<< HEAD
import argparse
import json
import sys
import time
from pathlib import Path
from typing import Iterable, List, Sequence
from urllib.parse import parse_qs, unquote, urlparse

from openai import OpenAI

from .mediawiki_api import WikiAPI
from .translator_openai import DEFAULT_MODEL, translate_text

DEFAULT_CONFIG_PATH = Path("config/settings.json")


def load_config(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:
        raise SystemExit(f"Config file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in config file {path}: {exc}") from exc


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Translate MediaWiki pages to a target language using OpenAI.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help=f"Path to config JSON (default: {DEFAULT_CONFIG_PATH})",
    )
    parser.add_argument(
        "--category",
        help="Translate all pages from this category (without the 'Category:' prefix).",
    )
    parser.add_argument(
        "--pages",
        nargs="+",
        help="Explicit list of page titles to translate.",
    )
    parser.add_argument(
        "--page-url",
        action="append",
        help="Full MediaWiki page URL; the title will be extracted automatically. Can be passed multiple times.",
    )
    parser.add_argument(
        "--pages-file",
        type=Path,
        help="Path to a text file with page titles, one per line.",
    )
    parser.add_argument(
        "--source-namespace",
        type=int,
        help="Numeric namespace ID to restrict category/allpages queries.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Maximum number of pages to translate from discovered sources.",
    )
    parser.add_argument(
        "--target-suffix",
        help="Suffix appended to a source title for target page (e.g. '/en').",
    )
    parser.add_argument(
        "--model",
        help="OpenAI model name to use (overrides config).",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        help="Seconds to wait between edits. Overrides config.options.sleep_seconds.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Do not save translations, just report what would happen.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite target pages even if they already exist.",
    )
    parser.add_argument(
        "--add-languages-tag",
        action="store_true",
        help="Ensure source pages contain a <languages/> tag (Translate extension).",
    )
    parser.add_argument(
        "--ensure-translate-tags",
        action="store_true",
        help="Ensure source pages are wrapped in <translate>...</translate>.",
    )
    parser.add_argument(
        "--mark-for-translation",
        action="store_true",
        help="Call pagetranslation API to mark the page for translation after updates.",
    )
    return parser.parse_args(argv)


def read_page_list_file(path: Path) -> List[str]:
    with path.open(encoding="utf-8") as handle:
        return [line.strip() for line in handle if line.strip()]


def unique_keep_order(items: Iterable[str]) -> List[str]:
    seen = set()
    result: List[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def extract_title_from_url(raw_url: str) -> str:
    """Resolve a wiki title from a full URL or return the string as-is."""
    if not raw_url:
        return raw_url
    parsed = urlparse(raw_url)
    if not parsed.scheme:
        return raw_url
    query = parse_qs(parsed.query)
    if "title" in query and query["title"]:
        return unquote(query["title"][0])
    path = parsed.path or ""
    if "/wiki/" in path:
        title = path.split("/wiki/", 1)[1]
    else:
        title = path.strip("/")
    title = unquote(title)
    title = title.replace("_", " ")
    return title or raw_url


def determine_pages(
    wiki: WikiAPI,
    args: argparse.Namespace,
    cfg_options: dict,
) -> List[str]:
    pages: List[str] = []

    if args.pages:
        pages.extend(args.pages)

    if args.page_url:
        pages.extend(extract_title_from_url(url) for url in args.page_url)

    if args.pages_file:
        pages.extend(read_page_list_file(args.pages_file))

    config_pages = cfg_options.get("pages")
    if isinstance(config_pages, list):
        pages.extend(str(title) for title in config_pages)

    config_urls = cfg_options.get("page_urls")
    if isinstance(config_urls, list):
        pages.extend(extract_title_from_url(str(url)) for url in config_urls)

    category = args.category or cfg_options.get("category")
    limit = args.limit or cfg_options.get("category_limit")
    namespace = args.source_namespace
    if namespace is None:
        namespace = cfg_options.get("source_namespace")

    if not pages and category:
        print(f"[Runner] Fetching pages from category: {category}")
        pages.extend(
            wiki.list_pages_in_category(
                category,
                namespace=namespace,
                limit=limit,
                include_subcategories=cfg_options.get("include_subcategories", False),
            )
        )

    if not pages:
        raise SystemExit("No pages provided. Use --pages/--pages-file/--category or config options.")

    pages = unique_keep_order(pages)
    if args.limit and len(pages) > args.limit:
        pages = pages[: args.limit]
    return pages


def build_target_title(source_title: str, suffix: str) -> str:
    if not suffix:
        return source_title
    if suffix.startswith(":"):
        return suffix[1:]
    return f"{source_title}{suffix}"


def ensure_languages_tag(
    wiki: WikiAPI,
    title: str,
    text: str,
    *,
    csrf: str,
    dry_run: bool,
    sleep_seconds: float,
    summary: str,
) -> str:
    """Add <languages/> to the source page when missing."""
    normalized = text.lower()
    if "<languages" in normalized:
        return text

    updated = "<languages/>\n\n" + text.lstrip()
    if dry_run:
        print(f"[Dry-Run] Would add <languages/> to source page: {title}")
        return updated

    wiki.save_page(title, updated, csrf, summary)
    if sleep_seconds:
        time.sleep(sleep_seconds)
    return updated


def ensure_translate_tags(
    wiki: WikiAPI,
    title: str,
    text: str,
    *,
    csrf: str,
    dry_run: bool,
    sleep_seconds: float,
    summary: str,
) -> str:
    """Wrap the page content in <translate> when absent (basic automation)."""
    if "<translate" in text.lower():
        return text

    stripped = text.lstrip()
    prefix_len = len(text) - len(stripped)
    prefix = text[:prefix_len]

    languages_line = ""
    remainder = stripped
    if stripped.lower().startswith("<languages"):
        parts = stripped.split("\n", 1)
        languages_line = parts[0].strip()
        remainder = parts[1] if len(parts) > 1 else ""

    body = remainder.strip()
    if not body:
        return text

    pieces: List[str] = []
    if prefix:
        pieces.append(prefix.rstrip("\n"))
    if languages_line:
        pieces.append(languages_line)
        pieces.append("")
    pieces.append("<translate>")
    pieces.append(body)
    pieces.append("</translate>")
    updated = "\n".join(pieces).strip("\n") + "\n"

    if dry_run:
        print(f"[Dry-Run] Would wrap page in <translate>: {title}")
        return updated

    wiki.save_page(title, updated, csrf, summary)
    if sleep_seconds:
        time.sleep(sleep_seconds)
    return updated


def main(argv: Sequence[str]) -> int:
    args = parse_args(argv)
    cfg = load_config(args.config)

    cfg_wiki = cfg.get("wiki") or {}
    cfg_openai = cfg.get("openai") or {}
    cfg_options = cfg.get("options") or {}

    required_keys = ("api_url", "user", "password")
    if not all(key in cfg_wiki for key in required_keys):
        raise SystemExit("Config.wiki must contain api_url, user, password.")
    if "api_key" not in cfg_openai:
        raise SystemExit("Config.openai must contain api_key.")

    wiki = WikiAPI(
        cfg_wiki["api_url"],
        cfg_wiki["user"],
        cfg_wiki["password"],
        login_return_url=cfg_options.get("login_return_url", "http://wiki.test.local/wiki/Main_Page"),
        max_retries=cfg_options.get("wiki_max_retries", 3),
        retry_backoff=cfg_options.get("wiki_retry_backoff", 1.5),
        request_timeout=cfg_options.get("wiki_request_timeout", 20),
    )
    client = OpenAI(
        api_key=cfg_openai["api_key"],
    )

    target_suffix = args.target_suffix or cfg_options.get("target_suffix", "/en")
    skip_existing = not args.force and cfg_options.get("skip_existing", True)
    dry_run = args.dry_run or cfg_options.get("dry_run", False)
    sleep_seconds = args.sleep if args.sleep is not None else cfg_options.get("sleep_seconds", 2)
    model = args.model or cfg_openai.get("model", DEFAULT_MODEL)
    summary = cfg_options.get("edit_summary", "Auto translated via OpenAI")
    add_languages_tag = args.add_languages_tag or cfg_options.get("add_languages_tag", False)
    languages_summary = cfg_options.get(
        "languages_tag_summary",
        "Add <languages/> tag for translation navigation",
    )
    ensure_translate = args.ensure_translate_tags or cfg_options.get("ensure_translate_tags", False)
    translate_summary = cfg_options.get(
        "translate_tag_summary",
        "Wrap content in <translate> for automated translations",
    )
    mark_for_translation = args.mark_for_translation or cfg_options.get("mark_for_translation", False)
    mark_summary = cfg_options.get(
        "mark_translation_summary",
        "Mark page for translation (automated)",
    )

    wiki.login()
    csrf_token = wiki.get_csrf() if not dry_run else ""

    pages = determine_pages(wiki, args, cfg_options)
    print(f"[Runner] Pages to process: {len(pages)}")

    processed = 0
    for title in pages:
        if target_suffix and title.endswith(target_suffix):
            print(f"[Skip] Source already looks translated: {title}")
            continue

        source_text = wiki.get_page(title)
        if not source_text:
            print(f"[Skip] Source missing or empty: {title}")
            continue

        if add_languages_tag:
            source_text = ensure_languages_tag(
                wiki,
                title,
                source_text,
                csrf=csrf_token,
                dry_run=dry_run,
                sleep_seconds=sleep_seconds,
                summary=languages_summary,
            )

        if ensure_translate:
            source_text = ensure_translate_tags(
                wiki,
                title,
                source_text,
                csrf=csrf_token,
                dry_run=dry_run,
                sleep_seconds=sleep_seconds,
                summary=translate_summary,
            )

        if mark_for_translation:
            if dry_run:
                print(f"[Dry-Run] Would mark page for translation: {title}")
            else:
                try:
                    wiki.mark_page_for_translation(title, csrf_token, mark_summary)
                except Exception as exc:  # noqa: BLE001
                    print(f"[Warn] Failed to mark '{title}' for translation: {exc}")
        target_title = build_target_title(title, target_suffix)
        if skip_existing and wiki.page_exists(target_title):
            print(f"[Skip] Target already exists: {target_title}")
            continue

        print(f"[Translate] {title} -> {target_title} (model={model})")
        translated = translate_text(
            client,
            source_text,
            model=model,
            source_language=cfg_options.get("source_language", "Russian"),
            target_language=cfg_options.get("target_language", "English"),
        )

        if dry_run:
            print(f"[Dry-Run] Would save translation to: {target_title}")
        else:
            wiki.save_page(target_title, translated, csrf_token, summary)
            processed += 1
            if sleep_seconds:
                time.sleep(sleep_seconds)

    print(f"[Runner] Completed. Translated pages saved: {processed}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
=======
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
>>>>>>> ecb36f6bdcb33cfd5c406aeb8dd23abdf2b632a6
