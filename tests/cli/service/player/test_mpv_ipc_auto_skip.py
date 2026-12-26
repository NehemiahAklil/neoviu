from unittest.mock import MagicMock, patch

import pytest

from viu_media.cli.service.player.ipc.mpv import MpvIPCPlayer, PlayerState
from viu_media.core.config.model import StreamConfig
from viu_media.libs.aniskip import SkipInterval

OPENING = SkipInterval("opening", 108.8, 198.8)
ENDING = SkipInterval("ending", 1193.4, 1283.4)


def make_player(auto_skip: bool = True) -> MpvIPCPlayer:
    config = StreamConfig(auto_skip=auto_skip)
    player = MpvIPCPlayer(config)
    player.ipc_client = MagicMock()
    player.player_state = PlayerState(config, "spider", "3")
    player._skip_intervals = [OPENING, ENDING]
    return player


def time_pos(player: MpvIPCPlayer, seconds: float) -> None:
    player._handle_mpv_message(
        {"event": "property-change", "name": "time-pos", "data": seconds}
    )


def seeks(player: MpvIPCPlayer) -> list[float]:
    return [
        call.args[0][1]
        for call in player.ipc_client.send_command.call_args_list
        if call.args[0][0] == "seek"
    ]


def test_skips_the_opening_and_ending_once_each() -> None:
    player = make_player()
    for second in (50, 110, 111, 198.8, 600, 1200, 1283.4, 1300):
        time_pos(player, second)
    assert seeks(player) == [198.8, 1283.4]


def test_seeking_back_into_a_skipped_opening_lets_it_play() -> None:
    player = make_player()
    time_pos(player, 110)
    time_pos(player, 120)  # the user seeked back to watch it
    assert seeks(player) == [198.8]


def test_reloading_the_file_skips_the_opening_again() -> None:
    player = make_player()
    player.player_first_run = True  # keep _configure_player from seeking
    time_pos(player, 110)
    player._handle_mpv_message({"event": "file-loaded"})
    time_pos(player, 110)
    assert seeks(player) == [198.8, 198.8]


def test_auto_skip_off_never_seeks() -> None:
    player = make_player(auto_skip=False)
    time_pos(player, 110)
    assert seeks(player) == []


def test_skip_times_are_looked_up_once_per_episode() -> None:
    player = make_player()
    player._skip_intervals = []
    player.anime = MagicMock(title="So I'm a Spider, So What?")
    with (
        patch("viu_media.cli.service.player.ipc.mpv.find_mal_id", return_value=37984),
        patch(
            "viu_media.cli.service.player.ipc.mpv.fetch_skip_intervals",
            return_value=[OPENING],
        ) as fetch,
        patch("threading.Thread") as thread,
    ):
        thread.side_effect = lambda target, args, daemon: MagicMock(
            start=lambda: target(*args)
        )
        for _ in range(3):
            player._handle_mpv_message(
                {"event": "property-change", "name": "duration", "data": 1421.5}
            )
        player.player_state.episode = "4"
        player._handle_mpv_message(
            {"event": "property-change", "name": "duration", "data": 1421.5}
        )

    assert [call.args for call in fetch.call_args_list] == [
        (37984, "3", 1421.5),
        (37984, "4", 1421.5),
    ]
    assert player._skip_result_queue.get_nowait() == ("3", [OPENING])


def scrub_to(player: MpvIPCPlayer, clock: list[float], *positions: float) -> None:
    """Seek through positions 50 ms apart, as holding an arrow key does."""
    for second in positions:
        player._handle_mpv_message({"event": "seek"})
        time_pos(player, second)
        clock[0] += 0.05


@pytest.fixture
def clock():
    now = [1000.0]
    with patch(
        "viu_media.cli.service.player.ipc.mpv.time.monotonic",
        side_effect=lambda: now[0],
    ):
        yield now


def test_scrubbing_through_the_ending_waits_to_see_where_you_land(clock) -> None:
    player = make_player()
    scrub_to(player, clock, 1180, 1185, 1190, 1195, 1200, 1205, 1210)
    assert seeks(player) == []

    clock[0] += 1
    time_pos(player, 1210)
    assert seeks(player) == [1283.4]


def test_scrubbing_past_the_ending_does_not_use_up_its_skip(clock) -> None:
    player = make_player()
    scrub_to(player, clock, 1250, 1300, 1350)  # overshot
    clock[0] += 1
    time_pos(player, 1350)
    scrub_to(player, clock, 1300, 1250)  # back into the ending
    clock[0] += 1
    time_pos(player, 1250)
    assert seeks(player) == [1283.4]


def test_landing_in_the_opening_while_paused_still_skips(clock) -> None:
    player = make_player()
    scrub_to(player, clock, 150)  # paused: no time-pos updates follow
    clock[0] += 1
    player._skip_if_inside_interval(player.player_state.stop_time_secs)
    assert seeks(player) == [198.8]
