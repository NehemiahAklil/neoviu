"""Opening and ending timestamps from the community AniSkip database.

AniSkip (https://aniskip.com) stores crowd-sourced skip intervals keyed by
MyAnimeList id and episode number. AniList can map an anime title to its
MyAnimeList id when the provider doesn't supply one.
"""

import logging
from dataclasses import dataclass
from typing import Literal, Optional

import httpx

logger = logging.getLogger(__name__)

ANISKIP_URL = "https://api.aniskip.com/v2/skip-times/{mal_id}/{episode}"
ANILIST_URL = "https://graphql.anilist.co"
TIMEOUT = 10

SkipKind = Literal["opening", "ending"]
_KINDS: dict[str, SkipKind] = {
    "op": "opening",
    "mixed-op": "opening",
    "ed": "ending",
    "mixed-ed": "ending",
}


@dataclass(frozen=True)
class SkipInterval:
    kind: SkipKind
    start: float
    end: float


def fetch_skip_intervals(
    mal_id: int, episode: str, episode_length: float = 0
) -> list[SkipInterval]:
    """Return the opening and ending intervals for one episode.

    episode_length lets AniSkip prefer timestamps submitted for a video of
    the same length; 0 accepts any submission. Returns [] when nothing is
    known or the service can't be reached.
    """
    try:
        episode_number = float(episode)
    except ValueError:
        return []
    if not episode_number.is_integer() or episode_number < 1:
        # AniSkip only indexes whole episode numbers.
        return []

    params = [("types[]", kind) for kind in _KINDS] + [
        ("episodeLength", str(int(episode_length)))
    ]
    url = ANISKIP_URL.format(mal_id=mal_id, episode=int(episode_number))
    try:
        response = httpx.get(url, params=params, timeout=TIMEOUT)
        # AniSkip answers 404 when it has no timestamps for the episode.
        if response.status_code == 404:
            return []
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as error:
        logger.warning("AniSkip lookup failed for %s/%s: %s", mal_id, episode, error)
        return []

    intervals: list[SkipInterval] = []
    for result in data.get("results") or []:
        kind = _KINDS.get(result.get("skipType", ""))
        interval = result.get("interval") or {}
        start, end = interval.get("startTime"), interval.get("endTime")
        if kind and isinstance(start, (int, float)) and isinstance(end, (int, float)):
            if end > start:
                intervals.append(SkipInterval(kind, float(start), float(end)))
    return sorted(intervals, key=lambda interval: interval.start)


def find_mal_id(title: str) -> Optional[int]:
    """Look up the MyAnimeList id of the anime AniList matches to title."""
    query = "query ($search: String) { Media(search: $search, type: ANIME) { idMal } }"
    try:
        response = httpx.post(
            ANILIST_URL,
            json={"query": query, "variables": {"search": title}},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        media = (response.json().get("data") or {}).get("Media") or {}
    except (httpx.HTTPError, ValueError) as error:
        logger.warning("AniList MyAnimeList id lookup failed for %r: %s", title, error)
        return None
    mal_id = media.get("idMal")
    return mal_id if isinstance(mal_id, int) else None
