import json
import unittest
from launcher_news import make_feed


class LauncherNewsTests(unittest.TestCase):
    release = dict(id=101, name="New build", tag_name="v1.0.0", body="**Released**",
                   draft=False, published_at="2026-12-01T13:00:00Z")
    issue = dict(number=42, title="Weekend news", body="[Notes](https://example.org)",
                 created_at="2026-12-02T13:00:00Z", state="open",
                 author_association="OWNER", labels=[{"name": "launcher-news"}])

    def posts(self, releases, issues):
        return json.loads(make_feed(releases, issues))["posts"]

    def test_sources_and_edits(self):
        posts = self.posts([self.release, dict(self.release, draft=True)],
                           [self.issue, dict(self.issue, state="closed"), dict(self.issue, labels=[]),
                            dict(self.issue, author_association="NONE"), dict(self.issue, pull_request={})])
        self.assertEqual(["news-42", "release-101"], [post["id"] for post in posts])
        self.assertEqual(["Notes", "Released"], [post["body"] for post in posts])
        edited = self.posts([], [dict(self.issue, title="Latest", body="Edited details")])[0]
        self.assertEqual(posts[0]["id"], edited["id"])
        self.assertEqual("Edited details", edited["body"])

    def test_bounds_and_order(self):
        issues = [dict(self.issue, number=n, created_at=f"2026-12-{n:02d}T00:00:00Z",
                       title="🌴" * 200, body="\x85" + "🌴" * 2000) for n in range(1, 26)]
        posts = self.posts([], issues)
        self.assertEqual((20, "news-25"), (len(posts), posts[0]["id"]))
        for post in posts:
            self.assertLessEqual(len(post["title"].encode("utf-16-le")), 240)
            self.assertLessEqual(len(post["body"].encode("utf-16-le")), 3000)
            self.assertNotIn("\x85", post["body"])


if __name__ == "__main__":
    unittest.main()
