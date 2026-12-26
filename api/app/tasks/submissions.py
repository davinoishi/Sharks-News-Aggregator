"""
Submission worker tasks for processing user-submitted links.
Handles URL validation, content fetch, and candidate source proposals.
"""
import logging
from typing import Optional
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.tasks.celery_app import celery

logger = logging.getLogger(__name__)


@celery.task(name="app.tasks.submissions.process_submission", bind=True)
def process_submission(self, submission_id: int):
    """
    Process a user-submitted link.

    Steps:
    1. Normalize and validate URL
    2. Fetch metadata
    3. Create raw_item
    4. Trigger enrichment
    5. Propose candidate source if domain is new

    Args:
        submission_id: ID of the submission to process
    """
    from app.models import StoryVariant, Submission, SubmissionStatus

    db = SessionLocal()
    try:
        # Load submission from database
        submission = db.query(Submission).filter(Submission.id == submission_id).first()
        if not submission:
            return {"error": "Submission not found", "submission_id": submission_id}

        logger.info("Processing submission %s: %s", submission_id, submission.url)

        # Step 1: Normalize URL
        normalized_url = normalize_url(submission.url)
        domain = extract_domain(normalized_url)

        # Step 2: Check for duplicates
        existing_variant = db.query(StoryVariant).filter(
            StoryVariant.url == normalized_url
        ).first()

        if existing_variant:
            submission.status = SubmissionStatus.DUPLICATE
            submission.story_variant_id = existing_variant.id
            submission.cluster_id = existing_variant.cluster_id
            db.commit()
            logger.info("  Duplicate found: variant %s", existing_variant.id)
            return {"status": "duplicate", "variant_id": existing_variant.id}

        # Step 2.5: SSRF guard (defense in depth — the row may predate validation
        # or DNS may have changed since submission).
        from app.core.url_guard import UrlNotAllowed, validate_url
        try:
            validate_url(normalized_url)
        except UrlNotAllowed as e:
            submission.status = SubmissionStatus.REJECTED
            submission.rejection_reason = "URL not allowed"
            db.commit()
            logger.warning("  ✗ Rejected by SSRF guard: %s", e)
            return {"status": "rejected", "reason": "url_not_allowed"}

        # Step 3: Fetch metadata
        try:
            metadata = fetch_url_metadata(normalized_url)
        except Exception as e:
            submission.status = SubmissionStatus.REJECTED
            submission.rejection_reason = f"Failed to fetch URL: {str(e)}"
            db.commit()
            logger.warning("  ✗ Failed to fetch URL: %s", e)
            return {"status": "rejected", "reason": str(e)}

        # Step 4: Create raw_item under the dedicated "User Submissions" source.
        # (A raw_items.source_id FK requires a real sources row — the old
        # hardcoded source_id=0 violated it and rejected every submission.)
        from app.tasks.ingest import create_raw_item

        source_id = get_or_create_user_submission_source(db)
        raw_item = create_raw_item(
            db=db,
            source_id=source_id,
            original_url=submission.url,
            raw_title=metadata.get('title'),
            raw_description=metadata.get('description'),
            source_item_id=None,
            published_at=None,
        )

        if not raw_item:
            submission.status = SubmissionStatus.DUPLICATE
            db.commit()
            logger.info("  Duplicate found during raw_item creation")
            return {"status": "duplicate"}

        # Step 5: Trigger enrichment
        from app.tasks.enrich import enrich_raw_item
        enrich_raw_item.delay(raw_item.id)

        # Step 6: Check if domain is new, create candidate source
        if not is_known_source(db, domain):
            create_candidate_source.delay(domain, submission_id)

        # Step 7: Update submission status
        submission.status = SubmissionStatus.PUBLISHED
        submission.raw_item_id = raw_item.id
        db.commit()

        logger.info("  ✓ Created raw_item %s, queued for enrichment", raw_item.id)

        return {
            "status": "success",
            "submission_id": submission_id,
            "raw_item_id": raw_item.id,
            "candidate_source_created": not is_known_source(db, domain)
        }

    except Exception as exc:
        # Mark submission as failed
        submission.status = SubmissionStatus.REJECTED
        submission.rejection_reason = str(exc)
        db.commit()
        logger.exception("  ✗ Error processing submission %s: %s", submission_id, exc)
        raise
    finally:
        db.close()


@celery.task(name="app.tasks.submissions.create_candidate_source")
def create_candidate_source(domain: str, submission_id: int):
    """
    Create or update candidate_source for a new domain.
    Attempts RSS discovery and queues for review.

    Args:
        domain: Domain name (e.g., example.com)
        submission_id: Original submission ID that discovered this source
    """
    from app.models import CandidateSource, CandidateSourceStatus

    db = SessionLocal()
    try:
        # Check if candidate already exists
        existing = db.query(CandidateSource).filter(CandidateSource.domain == domain).first()
        if existing:
            # Increment counter
            existing.times_submitted = (existing.times_submitted or 1) + 1
            db.commit()
            logger.info(
                "Candidate source already exists for %s, incremented counter to %s",
                domain, existing.times_submitted,
            )
            return {"status": "already_exists", "candidate_id": existing.id}

        # Attempt RSS discovery
        feed_url = discover_rss_feed(f"https://{domain}")

        # Create candidate source
        candidate = CandidateSource(
            domain=domain,
            base_url=f"https://{domain}",
            discovered_from_submission_id=submission_id,
            discovered_feed_url=feed_url,
            rss_discovery_attempted=True,
            rss_discovery_success=feed_url is not None,
            times_submitted=1,
            status=CandidateSourceStatus.QUEUED_FOR_REVIEW,
        )

        db.add(candidate)
        db.commit()

        logger.info(
            "Created candidate source for %s (RSS: %s)",
            domain, "found" if feed_url else "not found",
        )

        # TODO: Send notification for review (email, webhook, etc.)

        return {
            "status": "success",
            "domain": domain,
            "candidate_id": candidate.id,
            "feed_url": feed_url
        }

    finally:
        db.close()


# Stable identity for the synthetic source that owns user-submitted links.
# Defined in app.core.constants (re-exported here for back-compat) so the core
# helpers that must skip this source can import it without a cycle.
from app.core.constants import (  # noqa: E402
    USER_SUBMISSION_SOURCE_NAME,
    USER_SUBMISSION_SOURCE_URL,
)


def get_or_create_user_submission_source(db: Session) -> int:
    """Return the id of the dedicated "User Submissions" source, creating it once.

    User-submitted links need a real ``sources`` row to satisfy the
    ``raw_items.source_id`` foreign key. This source uses the API ingest method
    (a no-op stub), so the scheduled ingester never tries to fetch it.
    """
    from app.models import IngestMethod, Source, SourceCategory, SourceStatus

    source = db.query(Source).filter(
        Source.base_url == USER_SUBMISSION_SOURCE_URL
    ).first()
    if source:
        return source.id

    source = Source(
        name=USER_SUBMISSION_SOURCE_NAME,
        category=SourceCategory.OTHER,
        ingest_method=IngestMethod.API,
        base_url=USER_SUBMISSION_SOURCE_URL,
        feed_url=None,
        status=SourceStatus.APPROVED,
        priority=1000,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return source.id


def normalize_url(url: str) -> str:
    """
    Normalize URL for deduplication.
    Same implementation as in ingest.py
    """
    from app.tasks.ingest import normalize_url as ingest_normalize_url
    return ingest_normalize_url(url)


def extract_domain(url: str) -> str:
    """
    Extract domain from URL.

    Args:
        url: Full URL

    Returns:
        Domain (e.g., example.com)
    """
    parsed = urlparse(url)
    return parsed.netloc


def fetch_url_metadata(url: str) -> dict:
    """
    Fetch metadata from URL (title, description, etc.).
    Uses trafilatura for article extraction.

    Args:
        url: URL to fetch

    Returns:
        Dict with metadata
    """
    try:
        import trafilatura

        from app.core.url_guard import fetch_guarded

        # SSRF-guarded fetch: validates every redirect hop, caps body size,
        # and enforces the request timeout.
        response = fetch_guarded(url)
        response.raise_for_status()

        # Extract article content
        extracted = trafilatura.extract(
            response.text,
            output_format='json',
            include_comments=False,
            include_tables=False,
            with_metadata=True,
        )

        if extracted:
            import json
            data = json.loads(extracted)
            return {
                'title': data.get('title'),
                'description': data.get('description'),
                'text': data.get('text'),
                'author': data.get('author'),
                'published': data.get('date'),
                'canonical_url': str(response.url),
            }

        return {'canonical_url': str(response.url)}

    except Exception as e:
        raise Exception(f"Failed to fetch URL metadata: {str(e)}")


def is_known_source(db: Session, domain: str) -> bool:
    """
    Check if a domain is already an approved source.

    Args:
        db: Database session
        domain: Domain to check

    Returns:
        True if domain is a known source
    """
    from urllib.parse import urlparse

    from app.models import Source

    # Check if any source has this domain
    sources = db.query(Source).all()
    for source in sources:
        # Parse the base_url or feed_url to get domain
        if source.base_url:
            source_domain = urlparse(source.base_url).netloc
            if source_domain == domain:
                return True
        if source.feed_url:
            source_domain = urlparse(source.feed_url).netloc
            if source_domain == domain:
                return True

    return False


def discover_rss_feed(base_url: str) -> Optional[str]:
    """
    Attempt to discover RSS feed for a website.

    Strategies:
    1. Check <link> tags in HTML
    2. Try common RSS paths (/feed, /rss, /feed.xml, etc.)

    Args:
        base_url: Base URL of the website

    Returns:
        RSS feed URL if found, None otherwise
    """
    try:
        from bs4 import BeautifulSoup

        from app.core.url_guard import fetch_guarded

        # Fetch homepage (SSRF-guarded — base_url is derived from a submission).
        response = fetch_guarded(base_url, timeout=10)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, 'html.parser')

        # Look for RSS link tags
        rss_link = soup.find('link', {'type': 'application/rss+xml'})
        if rss_link and rss_link.get('href'):
            # Handle relative URLs
            href = rss_link['href']
            if href.startswith('http'):
                return href
            else:
                from urllib.parse import urljoin
                return urljoin(base_url, href)

        # Try common RSS paths
        common_paths = ['/feed', '/rss', '/feed.xml', '/rss.xml', '/atom.xml', '/feeds/posts/default']
        for path in common_paths:
            try:
                feed_url = f"{base_url.rstrip('/')}{path}"
                feed_response = fetch_guarded(feed_url, timeout=5)
                if feed_response.status_code == 200:
                    # Verify it's actually a feed
                    import feedparser
                    feed = feedparser.parse(feed_response.text)
                    if not feed.bozo and feed.entries:
                        return feed_url
            except:
                continue

        return None

    except Exception:
        return None
