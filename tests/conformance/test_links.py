"""Every page reachable by every demo user, in every role they hold, answers 200 and links only to pages that
also answer (no 403/404/500 behind a link: defect BUG-09). Same crawl as the external review, kept as a test."""
import re
from collections import deque

from html.parser import HTMLParser

from app.models import User


class _FormNesting(HTMLParser):
    """A <form> inside a <form> is dropped by browsers, so its buttons silently do nothing (round-2 defect)."""
    def __init__(self):
        super().__init__()
        self.depth, self.nested = 0, 0

    def handle_starttag(self, tag, attrs):
        if tag == "form":
            self.nested += self.depth > 0
            self.depth += 1

    def handle_endtag(self, tag):
        if tag == "form":
            self.depth = max(0, self.depth - 1)


def nested_forms(html: str) -> int:
    p = _FormNesting()
    p.feed(html)
    return p.nested

SKIP = re.compile(r"^/(logout|static/|api/)|/file/\d+|\.csv$")


def crawl(cl, start, limit=60):
    seen, bad, q = set(), [], deque([start])
    while q and len(seen) < limit:
        url = q.popleft()
        if url in seen:
            continue
        seen.add(url)
        r = cl.get(url)
        if r.status_code in (301, 302):
            loc = r.headers["Location"]
            q.append(loc if loc.startswith("/") else re.sub(r"^https?://[^/]+", "", loc))
            continue
        if r.status_code != 200:
            bad.append((url, r.status_code))
            continue
        if not r.mimetype.startswith("text/html"):
            continue
        if nested_forms(r.get_data(as_text=True)):
            bad.append((url, "nested <form>"))
        for href in re.findall(r'href="(/[^"#]*)', r.get_data(as_text=True)):
            href = href.replace("&amp;", "&")
            if not SKIP.search(href) and href not in seen:
                q.append(href)
    return bad, len(seen)


def test_no_broken_links_for_any_user_and_role(app, login):
    problems, pages = [], 0
    for u in User.query.filter_by(is_active=True).order_by(User.id):
        for role in sorted(u.roles):
            cl = login(u, role)
            bad, n = crawl(cl, "/")
            pages += n
            problems += [(u.full_name, role, url, code) for url, code in bad]
    assert pages > 200
    assert not problems, f"{len(problems)} broken links, e.g. {problems[:8]}"
