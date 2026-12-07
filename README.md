Video: https://youtu.be/onBWCDCgxyA (was too big for Github, sorry)

# Game of Nim (CS 457)

A two-player, turn-based game of Nim played from the terminal over TCP. An authoritative Python server holds the game state and talks to two terminal clients using a custom newline-delimited JSON protocol. The project is deployed on a Cisco CML topology with one router (R1) acting as the default gateway, DHCP server, and DNS server for the client and server subnets.

## Rules

- The board starts as three stacks of 3, 5, and 7 stones (or random sizes up to 10 with `--random`).
- Players alternate turns. On a turn, take 1 to 3 stones from exactly one non-empty stack.
- Whoever takes the last stone wins the round. Scores carry over between rematches.
- The first mover alternates on each rematch.

## Requirements

- Python 3.10 or newer
- Standard library only (`socket`, `threading`, `argparse`, `json`, `enum`, `time`, `datetime`, `random`, `sys`, `unittest`)

Nothing needs to be installed with pip.

## Running

Start the server on the game server node:

```
python3 server.py -p 8080
```

Start a client on each client node. `-i` takes the server's DNS hostname, which the client resolves through R1's DNS server:

```
python3 client.py -i server.conover.edu -p 8080 -n alice
python3 client.py -i server.conover.edu -p 8080 -n bob
```

At the prompt, type `<stack> <count>`. For example, `3 2` takes 2 stones from stack 3. Type `q` to quit on purpose.

### Command-line flags

| Program | Flag | Required | Description |
|---|---|---|---|
| server.py | `-p`, `--port` | yes | TCP port to listen on (binds `0.0.0.0`) |
| server.py | `--random` | no | Start each round with random stack sizes up to 10 |
| client.py | `-i` | yes | Server DNS hostname, e.g. `server.conover.edu` |
| client.py | `-p`, `--port` | yes | Server TCP port |
| client.py | `-n`, `--name` | yes | Player alias (1 to 32 characters). Reuse it to rejoin after a drop. |

## Disconnects and reconnection

- **Quitting on purpose** (`q`): the client sends `DISCONNECT`, and the opponent wins by forfeit right away.
- **Abrupt drop** (Ctrl+C, a killed process, a closed terminal, or a broken connection): the server marks the player `TEMPORARILY_DISCONNECTED`, pauses the match, and keeps the board, scores, and turn in memory for 60 seconds. The opponent is told the match is paused.
- **Reconnecting**: rerun the client with the **same `--name`** within 60 seconds. The server attaches the new socket to the held seat and sends `STATE_RESUME`, and play continues exactly where it stopped.
- If nobody returns within 60 seconds, the remaining player wins by forfeit and goes back to the lobby.

## Tests

```
python3 -m unittest -v
```

`test_nim.py` covers the game rules, message framing, and client rendering. `test_reconnect.py` covers the grace period, `STATE_RESUME`, forfeits, and name checks against the real server logic using fake sockets.

## Repository layout

| File | Contents |
|---|---|
| `server.py` | Threaded game server: accept loop, one worker thread per player, game FSM, grace period and reconnection |
| `client.py` | Terminal client: DNS resolution, board rendering, move prompts |
| `protocol.py` | Message types, JSON framing, and the line reader shared by client and server |
| `nim_game.py` | Pure game rules: board creation, move validation, move application |
| `test_nim.py`, `test_reconnect.py` | Unit tests |
| `statementofwork.md` | Sprint 0 statement of work |
| `protocol_blueprint.md` | Sprint 1 application protocol specification |
| `fsm_specification.md` | Sprint 1 server finite state machine |
| `concurrency_design.md` | Sprint 2 concurrency architecture |
| `Sprint4.yaml` | Sprint 4 CML topology export |
| `sprint_4_network_report.pdf`, `sprint_4_dns_lookup.pcap` | Sprint 4 network report and DNS capture |
| `gameplay.png` | Screenshot of a game in progress |
