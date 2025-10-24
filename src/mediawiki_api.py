<<<<<<< HEAD
import json
import time
from typing import Dict, List, Optional

import requests


class WikiAPI:
    """Thin wrapper around MediaWiki API with retries and helper utilities."""

    def __init__(
        self,
        api_url: str,
        username: str,
        password: str,
        *,
        login_return_url: str = "http://wiki.test.local/wiki/Main_Page",
        max_retries: int = 3,
        retry_backoff: float = 1.5,
        request_timeout: int = 20,
    ) -> None:
=======
import requests, json

class WikiAPI:
    def __init__(self, api_url, username, password):
>>>>>>> ecb36f6bdcb33cfd5c406aeb8dd23abdf2b632a6
        self.api_url = api_url
        self.session = requests.Session()
        self.username = username
        self.password = password
<<<<<<< HEAD
        self.login_return_url = login_return_url
        self.max_retries = max(1, max_retries)
        self.retry_backoff = max(0.1, retry_backoff)
        self.request_timeout = max(5, request_timeout)

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _request(
        self,
        method: str,
        *,
        params: Optional[Dict[str, str]] = None,
        data: Optional[Dict[str, str]] = None,
    ) -> Dict:
        """Perform a request with retries and return JSON payload."""
        last_exc: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                if method.upper() == "GET":
                    response = self.session.get(
                        self.api_url,
                        params=params,
                        timeout=self.request_timeout,
                    )
                else:
                    response = self.session.post(
                        self.api_url,
                        data=data,
                        timeout=self.request_timeout,
                    )

                response.raise_for_status()
                payload = response.json()
                if "error" in payload:
                    raise RuntimeError(payload["error"])
                return payload
            except (requests.RequestException, ValueError, RuntimeError) as exc:
                last_exc = exc
                if attempt >= self.max_retries:
                    break
                sleep_for = self.retry_backoff * attempt
                print(
                    f"[WikiAPI] Request failed ({exc}); retrying in {sleep_for:.1f}s "
                    f"[{attempt}/{self.max_retries}]"
                )
                time.sleep(sleep_for)

        assert last_exc is not None
        raise last_exc

    # ------------------------------------------------------------------ #
    # Authentication & tokens
    # ------------------------------------------------------------------ #
    def get_token(self, token_type: str = "login") -> str:
        payload = self._request(
            "GET",
            params={
                "action": "query",
                "meta": "tokens",
                "type": token_type,
                "format": "json",
            },
        )
        return next(iter(payload["query"]["tokens"].values()))

    def login(self) -> None:
        token = self.get_token("login")
        payload = self._request(
            "POST",
            data={
                "action": "clientlogin",
                "format": "json",
                "username": self.username,
                "password": self.password,
                "loginreturnurl": self.login_return_url,
                "logintoken": token,
            },
        )
        status = payload.get("clientlogin", {}).get("status")
        if status != "PASS":
            raise RuntimeError(f"Login failed: {json.dumps(payload, ensure_ascii=False)}")
        print(f"[WikiAPI] Logged in as {self.username}")

    def get_csrf(self) -> str:
        payload = self._request(
            "GET",
            params={
                "action": "query",
                "meta": "tokens",
                "format": "json",
            },
        )
        return payload["query"]["tokens"]["csrftoken"]

    # ------------------------------------------------------------------ #
    # Page helpers
    # ------------------------------------------------------------------ #
    def get_page(self, title: str) -> Optional[str]:
        payload = self._request(
            "GET",
            params={
                "action": "query",
                "prop": "revisions",
                "titles": title,
                "rvslots": "*",
                "rvprop": "content",
                "formatversion": "2",
                "format": "json",
            },
        )
        pages = payload.get("query", {}).get("pages", [])
        if not pages:
            return None
        revisions = pages[0].get("revisions")
        if not revisions:
            return None
        return revisions[0]["slots"]["main"]["content"]

    def page_exists(self, title: str) -> bool:
        payload = self._request(
            "GET",
            params={
                "action": "query",
                "prop": "info",
                "titles": title,
                "formatversion": "2",
                "format": "json",
            },
        )
        pages = payload.get("query", {}).get("pages", [])
        return bool(pages and not pages[0].get("missing"))

    def save_page(self, title: str, text: str, csrf: str, summary: str = "Auto update") -> None:
        payload = self._request(
            "POST",
            data={
                "action": "edit",
                "title": title,
                "text": text,
                "summary": summary,
                "token": csrf,
                "format": "json",
            },
        )
        if payload.get("edit", {}).get("result") != "Success":
            raise RuntimeError(f"Edit failed: {json.dumps(payload, ensure_ascii=False)}")
        print(f"[WikiAPI] Saved page: {title}")

    def list_pages_in_category(
        self,
        category: str,
        *,
        namespace: Optional[int] = None,
        limit: Optional[int] = None,
        include_subcategories: bool = False,
    ) -> List[str]:
        """Return page titles within a category."""
        collected: List[str] = []
        continuation: Optional[Dict[str, str]] = None

        while True:
            params = {
                "action": "query",
                "list": "categorymembers",
                "cmtitle": f"Category:{category}",
                "cmlimit": "500",
                "format": "json",
            }
            if namespace is not None:
                params["cmnamespace"] = str(namespace)
            if not include_subcategories:
                params["cmtype"] = "page|file"
            if continuation:
                params.update(continuation)

            payload = self._request("GET", params=params)
            members = payload.get("query", {}).get("categorymembers", [])
            for member in members:
                collected.append(member["title"])
                if limit and len(collected) >= limit:
                    return collected

            continuation = payload.get("continue")
            if not continuation:
                break

        return collected

    def search_pages(
        self,
        prefix: str,
        *,
        namespace: Optional[int] = None,
        limit: int = 50,
    ) -> List[str]:
        """Return page titles that start with the provided prefix."""
        params = {
            "action": "query",
            "list": "allpages",
            "apprefix": prefix,
            "aplimit": str(limit),
            "format": "json",
        }
        if namespace is not None:
            params["apnamespace"] = str(namespace)

        payload = self._request("GET", params=params)
        return [page["title"] for page in payload.get("query", {}).get("allpages", [])]

    def mark_page_for_translation(self, title: str, csrf: str, reason: str) -> None:
        """Mark a page for translation via the pagetranslation API (if available)."""
        payload = self._request(
            "POST",
            data={
                "action": "pagetranslation",
                "page": title,
                "do": "mark",
                "reason": reason,
                "token": csrf,
                "format": "json",
            },
        )
        if payload.get("pagetranslation", {}).get("status") not in {"mark", "ok", "success"}:
            raise RuntimeError(json.dumps(payload, ensure_ascii=False))
        print(f"[WikiAPI] Marked for translation: {title}")
=======

    def get_token(self, token_type="login"):
        r = self.session.get(self.api_url, params={
            "action": "query", "meta": "tokens", "type": token_type, "format": "json"
        })
        return list(r.json()["query"]["tokens"].values())[0]

    def login(self):
        token = self.get_token("login")
        data = {
            "action": "clientlogin",
            "format": "json",
            "username": self.username,
            "password": self.password,
            "loginreturnurl": "http://wiki.test.local/wiki/Main_Page",
            "logintoken": token
        }
        r = self.session.post(self.api_url, data=data)
        status = r.json().get("clientlogin", {}).get("status")
        if status != "PASS":
            raise RuntimeError(f"Login failed: {status}")
        print(f"✅ Logged in as {self.username}")

    def get_csrf(self):
        r = self.session.get(self.api_url, params={"action": "query", "meta": "tokens", "format": "json"})
        return r.json()["query"]["tokens"]["csrftoken"]

    def get_page(self, title):
        r = self.session.get(self.api_url, params={
            "action": "query", "prop": "revisions", "titles": title,
            "rvslots": "*", "rvprop": "content", "formatversion": "2", "format": "json"
        })
        pages = r.json()["query"]["pages"]
        if not pages or "revisions" not in pages[0]:
            return None
        return pages[0]["revisions"][0]["slots"]["main"]["content"]

    def save_page(self, title, text, csrf, summary="Auto update"):
        r = self.session.post(self.api_url, data={
            "action": "edit", "title": title, "text": text,
            "summary": summary, "token": csrf, "format": "json"
        })
        if r.json().get("edit", {}).get("result") != "Success":
            raise RuntimeError(f"Edit failed: {r.text}")
        print(f"💾 Saved: {title}")
>>>>>>> ecb36f6bdcb33cfd5c406aeb8dd23abdf2b632a6
