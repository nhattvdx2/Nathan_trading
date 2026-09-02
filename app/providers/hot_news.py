"""Provider "tin nóng" — tapchiphowall.com/market-updates.

Trang là Nuxt SSR: HTML trả về đã chứa sẵn 5 tin mới nhất ngay trong
`<article data-post-id="...">`, không có API JSON ẩn nào lộ ra (đã kiểm tra
thủ công) — nên đọc thẳng HTML thay vì đoán một endpoint không tồn tại. Parse
bằng `html.parser.HTMLParser` (thư viện chuẩn) thay vì regex vì nội dung tin
có thể chứa thẻ lồng bên trong (link mã cổ phiếu) — regex trên HTML lồng thẻ
dễ vỡ khi nguồn đổi định dạng dù chỉ một chút.
"""

from __future__ import annotations

from html.parser import HTMLParser
from typing import Any

import httpx

from app.core.i18n import iso_utc, parse_iso

USER_AGENT = "meridian-journal/1.0 (+https://github.com/nhatdx)"
SOURCE_NAME = "tapchiphowall.com"


class _PostListParser(HTMLParser):
    """Trích `<article data-post-id="…">` — bên trong có `<p class="post-text">`
    (nội dung tin, có thể lồng thẻ khác) và `<time datetime="…">` (giờ đăng,
    ISO 8601 kèm offset). Đếm độ sâu `<article>` để không cắt sớm nếu nguồn
    lồng article (không xảy ra trên thực tế nhưng an toàn hơn regex)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict[str, Any]] = []
        self._current: dict[str, Any] | None = None
        self._article_depth = 0
        self._in_text = False
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_d = dict(attrs)
        if tag == "article" and attrs_d.get("data-post-id"):
            self._current = {"id": attrs_d["data-post-id"], "text": "", "published_at": None}
            self._article_depth = 1
            return
        if self._current is None:
            return
        if tag == "article":
            self._article_depth += 1
        classes = (attrs_d.get("class") or "").split()
        if tag == "p" and "post-text" in classes:
            self._in_text = True
            self._text_parts = []
        if tag == "time" and attrs_d.get("datetime"):
            self._current["published_at"] = attrs_d["datetime"]

    def handle_endtag(self, tag: str) -> None:
        if self._current is None:
            return
        if tag == "p" and self._in_text:
            self._in_text = False
            self._current["text"] = " ".join("".join(self._text_parts).split())
        if tag == "article":
            self._article_depth -= 1
            if self._article_depth == 0:
                if self._current["text"] and self._current["published_at"]:
                    self.items.append(self._current)
                self._current = None

    def handle_data(self, data: str) -> None:
        if self._in_text:
            self._text_parts.append(data)


def parse_market_updates(html_text: str) -> list[dict[str, Any]]:
    """Trả tin theo đúng thứ tự trong trang (mới→cũ, khớp nguồn). Bỏ qua bài
    thiếu text hoặc thiếu published_at — không đoán giá trị mặc định."""
    parser = _PostListParser()
    parser.feed(html_text)
    articles = []
    for item in parser.items:
        published = parse_iso(item["published_at"])
        articles.append({
            "id": item["id"],
            "text": item["text"],
            "source": SOURCE_NAME,
            "published_at": iso_utc(published),
        })
    return articles


class HotNewsProvider:
    def __init__(self, *, url: str, timeout: float = 10.0) -> None:
        self.url = url
        self.timeout = timeout

    async def fetch(self) -> list[dict[str, Any]]:
        """Không bao giờ ném ra ngoài — lỗi mạng/parse trả [] , nơi gọi
        (hot_news_service.poll_once) coi như "không có tin mới lượt này",
        vòng lặp poll tiếp tục ở lượt sau chứ không dừng hẳn vì một lần lỗi."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                response = await client.get(
                    self.url, headers={"Accept": "text/html", "User-Agent": USER_AGENT},
                )
                response.raise_for_status()
            return parse_market_updates(response.text)
        except (httpx.HTTPError, ValueError):
            return []
