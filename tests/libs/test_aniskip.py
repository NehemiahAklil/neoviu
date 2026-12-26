import re

from pytest_httpx import HTTPXMock

from viu_media.libs.aniskip import SkipInterval, fetch_skip_intervals, find_mal_id

ANISKIP = re.compile(r"https://api\.aniskip\.com/v2/skip-times/37984/3\?.*")


def test_fetch_returns_openings_and_endings_in_order(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        url=ANISKIP,
        json={
            "found": True,
            "results": [
                {
                    "interval": {"startTime": 1193.4, "endTime": 1283.4},
                    "skipType": "ed",
                },
                {"interval": {"startTime": 108.8, "endTime": 198.8}, "skipType": "op"},
                {"interval": {"startTime": 0, "endTime": 30}, "skipType": "recap"},
            ],
        },
    )

    assert fetch_skip_intervals(37984, "3", 1421.5) == [
        SkipInterval("opening", 108.8, 198.8),
        SkipInterval("ending", 1193.4, 1283.4),
    ]
    assert "episodeLength=1421" in str(httpx_mock.get_request().url)


def test_fetch_returns_nothing_when_aniskip_has_no_data(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(url=ANISKIP, status_code=404, json={"found": False})
    assert fetch_skip_intervals(37984, "3") == []


def test_fetch_returns_nothing_when_aniskip_is_down(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(url=ANISKIP, status_code=500)
    assert fetch_skip_intervals(37984, "3") == []


def test_fetch_skips_episodes_aniskip_cannot_index() -> None:
    # No request is made: pytest-httpx fails the test on unexpected requests.
    assert fetch_skip_intervals(37984, "12.5") == []
    assert fetch_skip_intervals(37984, "special") == []


def test_find_mal_id_asks_anilist(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        url="https://graphql.anilist.co", json={"data": {"Media": {"idMal": 37984}}}
    )
    assert find_mal_id("So I'm a Spider, So What?") == 37984


def test_find_mal_id_handles_titles_without_a_match(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        url="https://graphql.anilist.co", json={"data": {"Media": None}}
    )
    assert find_mal_id("no such anime") is None
