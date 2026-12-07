"""Tests for the grace period, STATE_RESUME, and forfeit paths."""

import contextlib
import io
import time
import unittest

from protocol import (
    ERROR, FORFEIT, GAME_OVER, LOBBY_FULL, LOBBY_WAIT, NAME_TAKEN,
    OPPONENT_DISCONNECTED, OPPONENT_RECONNECTED, PLAYER_1, PLAYER_2,
    STATE_RESUME, STATE_UPDATE, TEMPORARILY_DISCONNECTED, WRONG_STATE,
    decode_line, is_valid_name,
)
from server import ClientLeft, NimServer, State


class FakeSocket:
    """Records what the server sends instead of touching the network."""

    def __init__(self):
        self.sent = b""

    def sendall(self, data):
        self.sent += data

    def shutdown(self, how):
        pass

    def close(self):
        pass

    def messages(self):
        return [decode_line(line) for line in self.sent.splitlines()]

    def types(self):
        return [message["msg_type"] for message in self.messages()]

    def last(self, msg_type):
        found = [m for m in self.messages() if m["msg_type"] == msg_type]
        return found[-1]["payload"]


def seat(server, role, name):
    sock = FakeSocket()
    server.sockets[role] = sock
    server.register_player(role, name)
    return sock


class ReconnectTests(unittest.TestCase):

    def setUp(self):
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        self.server = NimServer(False)
        self.server.state = State.WAITING_FOR_PLAYERS
        self.alice = seat(self.server, PLAYER_1, "alice")
        self.bob = seat(self.server, PLAYER_2, "bob")
        self.server.handle_move(PLAYER_1, {"stack": 2, "count": 3})
        self.server.scores[PLAYER_1] = 2

    def drop_alice(self):
        self.server.teardown(self.alice, PLAYER_1, "ConnectionResetError")

    def test_abrupt_drop_preserves_state(self):
        self.drop_alice()
        self.assertEqual(self.server.state, State.WAITING_FOR_RECONNECT)
        self.assertEqual(self.server.stacks, [3, 5, 4])
        self.assertEqual(self.server.active_player, PLAYER_2)
        self.assertEqual(self.server.scores[PLAYER_1], 2)
        notice = self.bob.last(OPPONENT_DISCONNECTED)
        self.assertEqual(notice["status"], TEMPORARILY_DISCONNECTED)
        self.assertEqual(notice["name"], "alice")

    def test_moves_are_refused_while_paused(self):
        self.drop_alice()
        self.server.handle_move(PLAYER_2, {"stack": 0, "count": 1})
        self.assertEqual(self.bob.last(ERROR)["code"], WRONG_STATE)
        self.assertEqual(self.server.stacks, [3, 5, 4])

    def test_returning_player_resumes(self):
        self.drop_alice()
        returned = seat(self.server, PLAYER_1, "alice")
        resume = returned.last(STATE_RESUME)
        self.assertEqual(resume["your_role"], PLAYER_1)
        self.assertEqual(resume["stacks"], [3, 5, 4])
        self.assertEqual(resume["active_player"], PLAYER_2)
        self.assertEqual(resume["scores"][PLAYER_1], 2)
        self.assertEqual(self.bob.types()[-2:],
                         [OPPONENT_RECONNECTED, STATE_UPDATE])
        self.assertEqual(self.server.state, State.PLAYER_TURN)

    def test_play_continues_after_resume(self):
        self.drop_alice()
        seat(self.server, PLAYER_1, "alice")
        self.server.handle_move(PLAYER_2, {"stack": 0, "count": 1})
        self.assertEqual(self.server.stacks, [2, 5, 4])
        self.assertEqual(self.server.active_player, PLAYER_1)

    def test_stranger_cannot_take_the_held_seat(self):
        self.drop_alice()
        with self.assertRaises(ClientLeft):
            seat(self.server, PLAYER_1, "mallory")
        stranger = self.server.sockets[PLAYER_1]
        self.assertEqual(stranger.last(ERROR)["code"], LOBBY_FULL)
        self.server.teardown(stranger, PLAYER_1, None)
        self.assertEqual(self.server.state, State.WAITING_FOR_RECONNECT)
        self.assertEqual(self.server.names[PLAYER_1], "alice")

    def test_grace_expiry_forfeits(self):
        self.drop_alice()
        self.server.grace_deadline = time.monotonic() - 1
        self.server.expire_grace()
        self.assertEqual(self.bob.last(GAME_OVER)["reason"], FORFEIT)
        self.assertEqual(self.bob.types()[-1], LOBBY_WAIT)
        self.assertEqual(self.server.state, State.WAITING_FOR_PLAYERS)
        self.assertIsNone(self.server.names[PLAYER_1])

    def test_grace_not_expired_early(self):
        self.drop_alice()
        self.server.expire_grace()
        self.assertEqual(self.server.state, State.WAITING_FOR_RECONNECT)

    def test_deliberate_disconnect_forfeits_at_once(self):
        self.server.teardown(self.alice, PLAYER_1, None)
        self.assertEqual(self.bob.last(GAME_OVER)["winner"], PLAYER_2)
        self.assertEqual(self.server.state, State.WAITING_FOR_PLAYERS)

    def test_survivor_leaving_during_grace_ends_match(self):
        self.drop_alice()
        self.server.teardown(self.bob, PLAYER_2, None)
        self.assertEqual(self.server.state, State.WAITING_FOR_PLAYERS)
        self.assertEqual(self.server.names, {PLAYER_1: None, PLAYER_2: None})


class AdmissionTests(unittest.TestCase):

    def setUp(self):
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        self.server = NimServer(False)
        self.server.state = State.WAITING_FOR_PLAYERS

    def test_duplicate_name_is_refused(self):
        seat(self.server, PLAYER_1, "alice")
        with self.assertRaises(ClientLeft):
            seat(self.server, PLAYER_2, "alice")
        refused = self.server.sockets[PLAYER_2]
        self.assertEqual(refused.last(ERROR)["code"], NAME_TAKEN)

    def test_name_validation(self):
        self.assertTrue(is_valid_name("alice"))
        self.assertFalse(is_valid_name(""))
        self.assertFalse(is_valid_name("   "))
        self.assertFalse(is_valid_name("a" * 33))
        self.assertFalse(is_valid_name(5))


if __name__ == "__main__":
    unittest.main()
