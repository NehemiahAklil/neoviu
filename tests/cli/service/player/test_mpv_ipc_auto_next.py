from unittest.mock import patch

import pytest

from viu_media.cli.service.player.ipc.mpv import MpvIPCPlayer
from viu_media.core.config.model import StreamConfig


@pytest.fixture
def player() -> MpvIPCPlayer:
    return MpvIPCPlayer(StreamConfig(auto_next=True))


def test_auto_next_waits_for_the_episode_to_end(player: MpvIPCPlayer) -> None:
    with patch.object(player, "_next_episode") as next_episode:
        player._handle_mpv_message(
            {"event": "property-change", "name": "percent-pos", "data": 95.0}
        )
        next_episode.assert_not_called()

        player._handle_mpv_message({"event": "end-file", "reason": "eof"})
        next_episode.assert_called_once()


@pytest.mark.parametrize("reason", ["stop", "quit", "error"])
def test_auto_next_ignores_files_that_did_not_finish(
    player: MpvIPCPlayer, reason: str
) -> None:
    with patch.object(player, "_next_episode") as next_episode:
        player._handle_mpv_message({"event": "end-file", "reason": reason})
    next_episode.assert_not_called()


def test_auto_next_off_stays_on_the_episode() -> None:
    player = MpvIPCPlayer(StreamConfig(auto_next=False))
    with patch.object(player, "_next_episode") as next_episode:
        player._handle_mpv_message({"event": "end-file", "reason": "eof"})
    next_episode.assert_not_called()
