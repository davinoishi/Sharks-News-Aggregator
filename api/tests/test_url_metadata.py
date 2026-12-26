"""fetch_url_metadata must bring back title and date, not only the text.

trafilatura 1.12 leaves the metadata out of its JSON unless asked (`with_metadata`),
without an error: every submitted link would have lost its title.
"""
from types import SimpleNamespace

from app.tasks.submissions import fetch_url_metadata

HTML = """<html lang="en"><head>
<title>Sharks beat Golden Knights in overtime</title>
<meta property="og:title" content="Sharks beat Golden Knights in overtime">
<meta property="article:published_time" content="2026-12-26T10:00:00Z">
</head><body><article><h1>Sharks beat Golden Knights in overtime</h1>
<p>%s</p><p>%s</p></article></body></html>""" % (
    "The San Jose Sharks came back from two goals down on Saturday night. " * 5,
    "Macklin Celebrini scored the winner two minutes into overtime. " * 5,
)


def test_title_and_date_come_back(monkeypatch):
    response = SimpleNamespace(
        text=HTML, url="https://example.com/a", raise_for_status=lambda: None
    )
    monkeypatch.setattr("app.core.url_guard.fetch_guarded", lambda url: response)

    data = fetch_url_metadata("https://example.com/a")

    assert data["title"] == "Sharks beat Golden Knights in overtime"
    assert data["published"] == "2026-12-26"
    assert "came back from two goals down" in data["text"]
