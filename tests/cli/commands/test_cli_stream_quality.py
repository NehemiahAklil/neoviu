from contextlib import nullcontext
from unittest.mock import MagicMock, patch

import pytest

from viu_media.cli.commands.search import stream_anime
from viu_media.core.config import AppConfig
from viu_media.libs.provider.anime.types import (
    Anime,
    PageInfo,
    AnimeEpisodes,
    EpisodeStream,
    Server,
)


@pytest.mark.parametrize(
    ("preferred", "available", "selected"),
    [
        ("720", ["1080", "720"], "720"),
        ("800", ["1080", "800"], "800"),
        ("1080", ["800"], "800"),
    ],
)
def test_cli_plays_the_selected_quality_without_an_extra_prompt(
    preferred: str, available: list[str], selected: str
) -> None:
    config = AppConfig.model_validate({"stream": {"quality": preferred}})
    provider = MagicMock()
    provider.episode_streams.return_value = iter(
        [
            Server(
                name="test",
                links=[
                    EpisodeStream(
                        link=f"https://video.example/{quality}.m3u8", quality=quality
                    )
                    for quality in available
                ],
            )
        ]
    )
    selector = MagicMock()
    feedback = MagicMock()
    feedback.progress.return_value = nullcontext()
    anime = Anime(id="test", title="Naruto", episodes=AnimeEpisodes(sub=["1"]))

    with patch("viu_media.cli.service.player.service.PlayerService") as player:
        stream_anime(config, provider, selector, feedback, anime, "1", "Naruto")

    assert player.return_value.play.call_args.args[0].url == (
        f"https://video.example/{selected}.m3u8"
    )
    assert provider.episode_streams.call_args.args[0].quality == preferred
    selector.choose.assert_not_called()


def test_search_auto_selects_the_closest_title_without_prompting() -> None:
    from click.testing import CliRunner

    from viu_media.cli.commands.search import search
    from viu_media.libs.provider.anime.types import SearchResult, SearchResults

    config = AppConfig.model_validate({"general": {"auto_select_anime_result": True}})
    provider = MagicMock()
    provider.search.return_value = SearchResults(
        page_info=PageInfo(),
        results=[
            SearchResult(id="a", title="Spider Riders", episodes=AnimeEpisodes(sub=[])),
            SearchResult(
                id="b",
                title="So I'm a Spider, So What?",
                episodes=AnimeEpisodes(sub=[]),
            ),
        ],
    )
    provider.get.return_value = Anime(
        id="b",
        title="So I'm a Spider, So What?",
        episodes=AnimeEpisodes(sub=["1", "2", "3", "4"]),
    )
    selector = MagicMock()

    with (
        patch(
            "viu_media.libs.provider.anime.provider.create_provider",
            return_value=provider,
        ),
        patch(
            "viu_media.libs.selectors.selector.create_selector", return_value=selector
        ),
        patch("viu_media.cli.commands.search.stream_anime") as stream,
    ):
        result = CliRunner().invoke(
            search, ["-t", "so i'm a spider so what", "-r", "2:3"], obj=config
        )

    assert result.exit_code == 0, result.output
    assert provider.get.call_args.args[0].id == "b"
    assert [c.args[5] for c in stream.call_args_list] == ["3"]
    selector.choose.assert_not_called()
