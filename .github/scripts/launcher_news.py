"""Generate launcher-news.json from public releases and maintainer announcements."""
import argparse
import base64
import json
import os
import re
import subprocess
import unicodedata
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def api(path, payload=None):
    repo = os.environ["GITHUB_REPOSITORY"]
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Jungle-War-Machines-news"}
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(f"https://api.github.com/repos/{repo}/{path}", data=data,
                      headers=headers, method="PUT" if data is not None else "GET")
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def plain(text):
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"!?(?:\[([^\]]+)\])\(https?://[^)]+\)", r"\1", text)
    text = re.sub(r"^\s*#{1,6}\s+", "", text, flags=re.M)
    text = text.replace("**", "").replace("`", "")
    text = "".join(c for c in text if c in "\n\r\t" or unicodedata.category(c) != "Cc")
    return text.strip()


def limit(text, maximum):
    # The Windows reader uses UTF-16 code units for field limits.
    encoded = text.encode("utf-16-le")
    if len(encoded) <= maximum * 2:
        return text
    return encoded[:(maximum - 1) * 2].decode("utf-16-le", "ignore").rstrip() + "…"


def make_feed(releases, issues):
    items = []
    for r in releases:
        if r["draft"] or not r["published_at"]:
            continue
        items.append((r["published_at"], f'release-{r["id"]}', r["name"] or r["tag_name"],
                      plain(r["body"] or "") or "Available from the game's GitHub releases page."))
    for issue in issues:
        if ("pull_request" in issue or issue["state"] != "open"
                or issue["author_association"] not in {"OWNER", "MEMBER", "COLLABORATOR"}
                or not any(label["name"] == "launcher-news" for label in issue["labels"])):
            continue
        body = plain(issue["body"] or "")
        if body:
            items.append((issue["created_at"], f'news-{issue["number"]}', issue["title"], body))
    posts = [{"id": key, "date": timestamp[:10], "title": limit(" ".join(plain(title).split()) or "Jungle War Machines update", 120),
              "body": limit(body, 1500)} for timestamp, key, title, body in sorted(items, reverse=True)[:20]]
    tags = sorted({r["tag_name"] for r in releases if not r["draft"] and r["published_at"]
                   and re.fullmatch(r"v[0-9][a-zA-Z0-9.+-]{0,99}", r["tag_name"])})
    return (json.dumps({"schema": 1, "posts": posts, "release_tags": tags},
                       ensure_ascii=False, indent=2) + "\n").encode()


def news_sources():
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    query = """query($owner:String!, $name:String!) {
      repository(owner:$owner,name:$name) {
        releases(first:100,orderBy:{field:CREATED_AT,direction:DESC}) {
          nodes {id:databaseId name tag_name:tagName body:description published_at:publishedAt draft:isDraft}
        }
        issues(first:100,states:[OPEN],labels:["launcher-news"],orderBy:{field:CREATED_AT,direction:DESC}) {
          nodes {number title body state author_association:authorAssociation created_at:createdAt}
        }
      }
    }"""
    result = subprocess.run(["gh", "api", "graphql", "-f", "query=" + query,
                             "-f", "owner=" + owner, "-f", "name=" + repo],
                            capture_output=True, check=True, encoding="utf-8")
    repository = json.loads(result.stdout)["data"]["repository"]
    issues = repository["issues"]["nodes"]
    for issue in issues:
        issue["state"] = issue["state"].lower()
        # The query only returns open issues carrying this exact label.
        issue["labels"] = [{"name": "launcher-news"}]
    return repository["releases"]["nodes"], issues


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    releases, issues = news_sources()
    content = make_feed(releases, issues)
    if not args.publish:
        print(content.decode())
        return
    path = "contents/launcher-news.json"
    try:
        existing = api(path)
    except HTTPError as error:
        if error.code != 404:
            raise
        existing = None
    if existing and base64.b64decode(existing["content"]) == content:
        print("Launcher news is current.")
        return
    payload = {"message": "Refresh launcher news", "content": base64.b64encode(content).decode()}
    if existing:
        payload["sha"] = existing["sha"]
    result = api(path, payload)
    print("Published launcher news at", result["commit"]["sha"])


if __name__ == "__main__":
    main()
