import requests, json

class WikiAPI:
    def __init__(self, api_url, username, password):
        self.api_url = api_url
        self.session = requests.Session()
        self.username = username
        self.password = password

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
