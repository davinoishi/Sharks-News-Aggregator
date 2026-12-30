"""A rebuilt app (empty database) must not repost what BlueSky already has."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.models import (
    BlueSkyPost,
    Cluster,
    ClusterVariant,
    EventType,
    IngestMethod,
    PostStatus,
    RawItem,
    Source,
    SourceCategory,
    StoryVariant,
)
from app.services.bluesky import BlueSkyService, PostResult
from app.tasks import bluesky as task

NOW = datetime.now(timezone.utc).replace(microsecond=0)
NEWEST_POST = NOW - timedelta(hours=6)


class FakeService:
    """Stands in for the BlueSky account."""

    def __init__(self, newest=NEWEST_POST, readable=True):
        self.newest, self.readable = newest, readable
        self.lookups, self.posted = 0, []

    def newest_post_time(self):
        self.lookups += 1
        if not self.readable:
            raise RuntimeError("no network")
        return self.newest

    def health_check(self):
        return True

    def create_post(self, text, link_url, link_title, link_description):
        self.posted.append(link_title)
        return PostResult(True, f"at://x/{len(self.posted)}", "cid", None)


@pytest.fixture
def run(pg_db, monkeypatch):
    """Run the posting task on the test session, past the 5-minute cooldown."""
    monkeypatch.setattr(task.settings, "bluesky_enabled", True)
    monkeypatch.setattr(task, "SessionLocal", lambda: pg_db)
    monkeypatch.setattr(pg_db, "close", lambda: None)
    monkeypatch.setattr(pg_db, "autoflush", False)  # as in production

    def _run(service):
        monkeypatch.setattr("app.services.bluesky.get_service", lambda: service)
        pg_db.query(BlueSkyPost).update({"posted_at": NOW - timedelta(hours=1)})
        return task.post_new_clusters()

    return _run


def _story(db, title, when, older_article=None):
    """One cluster. ``older_article`` adds a second, earlier-published member."""
    source = db.query(Source).first()
    if not source:
        source = Source(
            name="Src", category=SourceCategory.PRESS,
            ingest_method=IngestMethod.RSS, base_url="https://src.example.com",
        )
        db.add(source)
        db.flush()
    cluster = Cluster(
        headline=title, event_type=EventType.GAME, first_seen_at=when,
        last_seen_at=when, source_count=1, tokens=[], entities_agg=[],
    )
    db.add(cluster)
    db.flush()
    for n, published in enumerate(filter(None, (when, older_article))):
        url = f"https://src.example.com/{title}-{n}"
        raw = RawItem(source_id=source.id, original_url=url, canonical_url=url, raw_title=title)
        db.add(raw)
        db.flush()
        variant = StoryVariant(
            raw_item_id=raw.id, source_id=source.id, url=url, title=title,
            published_at=published, tokens=[], entities=[], event_type=EventType.GAME,
        )
        db.add(variant)
        db.flush()
        db.add(ClusterVariant(cluster_id=cluster.id, variant_id=variant.id, similarity_score=1.0))
    db.commit()
    return cluster


def test_empty_database_posts_only_stories_newer_than_the_account(pg_db, run):
    service = FakeService()
    _story(pg_db, "old", NEWEST_POST - timedelta(hours=1))
    _story(pg_db, "new", NEWEST_POST + timedelta(hours=1))

    run(service)
    run(service)

    assert service.posted == ["new"]


def test_old_story_arriving_after_the_first_new_post_is_not_posted(pg_db, run):
    service = FakeService()
    _story(pg_db, "new", NEWEST_POST + timedelta(hours=1))
    run(service)
    _story(pg_db, "late", NEWEST_POST - timedelta(days=2))
    run(service)

    assert service.posted == ["new"]
    assert service.lookups == 1  # the date is kept, not read again


def test_story_with_an_older_article_is_not_posted(pg_db, run):
    """first_seen_at is the creating article's date, which can be the later one."""
    service = FakeService()
    _story(
        pg_db, "follow-up", NEWEST_POST + timedelta(hours=1),
        older_article=NEWEST_POST - timedelta(hours=1),
    )
    run(service)
    assert service.posted == []


def test_nothing_is_posted_while_bluesky_cannot_be_read(pg_db, run):
    service = FakeService(readable=False)
    _story(pg_db, "new", NEWEST_POST + timedelta(hours=1))

    assert run(service)["status"] == "error"
    assert service.posted == []

    service.readable = True
    run(service)
    assert service.posted == ["new"]


def test_new_account_has_no_limit(pg_db, run):
    service = FakeService(newest=None)
    _story(pg_db, "first", NOW - timedelta(days=3))
    run(service)
    assert service.posted == ["first"]


def test_running_database_is_unaffected(pg_db, run):
    """A database with its own posts still sends a story that arrives late."""
    service = FakeService()
    done = _story(pg_db, "done", NOW - timedelta(days=1))
    pg_db.add(BlueSkyPost(cluster_id=done.id, status=PostStatus.POSTED))
    _story(pg_db, "late", NEWEST_POST - timedelta(hours=1))
    run(service)

    assert service.posted == ["late"]
    assert service.lookups == 0


def _service_with(items):
    service = BlueSkyService(handle="h", app_password="p")
    service._client = SimpleNamespace(
        get_author_feed=lambda *a, **k: SimpleNamespace(feed=items)
    )
    return service


def _item(indexed_at, reason=None):
    return SimpleNamespace(post=SimpleNamespace(indexed_at=indexed_at), reason=reason)


def test_newest_post_time_ignores_reposts():
    service = _service_with([
        _item("2026-12-30T09:00:00.000Z", reason="repost"),
        _item("2026-12-30T04:25:26.123Z"),
        _item("2026-12-30T02:25:25.799Z"),
    ])
    assert service.newest_post_time() == datetime(
        2026, 12, 30, 4, 25, 26, 123000, tzinfo=timezone.utc
    )


def test_newest_post_time_tells_empty_from_unknown():
    assert _service_with([]).newest_post_time() is None
    with pytest.raises(RuntimeError):
        _service_with([_item("2026-12-30T09:00:00.000Z", reason="repost")]).newest_post_time()
