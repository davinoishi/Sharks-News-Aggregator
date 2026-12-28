"""Title-keyword relevance: the front-office rule (no database needed)."""
from app.enrichment.classify import check_sharks_relevance


def test_gm_in_title_is_relevant_without_team_name():
    assert check_sharks_relevance(None, "Mike Grier’s Veteran Acquisitions Have Been Questionable", [])
    assert check_sharks_relevance(None, "Misa on Grier Telling Him That He Wasn't Being Traded", [])


def test_other_teams_news_stays_out():
    assert not check_sharks_relevance(None, "Leafs To Fire Jim Hiller, Hire Gerard Gallant As Interim Coach", [])
    # Whole word only.
    assert not check_sharks_relevance(None, "Griersson signs in Sweden", [])
