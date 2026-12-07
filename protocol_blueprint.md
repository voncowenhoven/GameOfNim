# Nim Application Protocol Blueprint

# CS 457, Sprint 1 Game: Nim (2-player, turn-based, terminal client) Transport: TCP Serialization: UTF-8 JSON Framing: Newline-delimited JSON, one object per line, as God intended

# Rules
The board is a list of three stacks that represents a non-negative number of stones, default state [3, 5, 7], though each of the three stacks can have a random amount up to 10 if the game is started with the --random flag passed.

Players alternate turns. On a turn, the active player removes at least 1 stone from exactly one non-empty stack. They may remove up to three stones from any one stack. The player who removes the last object wins. There are no draws in Nim, whoever picks up the last stone wins.

PLAYER_1 moves first in round 1. The first mover alternates on each rematch.
The server is authoritative. Clients only ever render STATE_UPDATE messages.

# Transport/Framing
Every message is a serialized, compacted JSON object encoded as UTF-8 and terminated with \n.

# Message Types
"PLAYER_1" is the first player to connect, and "PLAYER_2" is the next player after that.

# Message Envelopes/Style
Every message between server and client follows this schema;

| Key | Type | Description |
|---|---|---|
| msg_type | string | One of the message types below |
| player_id | string or null | Sender. "PLAYER_1" or "PLAYER_2" for client messages, "SERVER" for server messages. This is null on CONNECT until the role is assigned. |
| payload | object | Message-specific fields in JSON |
| timestamp | string | UTC time the message was sent, e.g. "2026-10-04T20:00:00Z" |

CONNECT (Client -> Server): Join the game, or rejoin a paused match. Must be the first message sent or else the game couldn't happen. Duh.
Payload: name (string, 1 to 32 characters, from the client's --name flag). The server uses the name to recognize a returning player. A missing or invalid name gets fatal ERROR MALFORMED_MESSAGE.

Example: `{"msg_type":"CONNECT","player_id":null,"payload":{"name":"alice"},"timestamp":"2026-10-04T20:00:00Z"}`

LOBBY_WAIT (Server -> Client): Tells the first player the server is waiting for an opponent.
Payload: message (string)

Example: `{"msg_type":"LOBBY_WAIT","player_id":"SERVER","payload":{"message":"Waiting for an opponent..."},"timestamp":"2026-10-04T20:00:01Z"}`

GAME_START (Server -> Both): Starts a round, tells each client its role, and states which player moves first.
Payload: your_role (string), opponent (string), stacks (int array), first_turn (string)

Example: `{"msg_type":"GAME_START","player_id":"SERVER","payload":{"your_role":"PLAYER_1","opponent":"PLAYER_2","stacks":[3,5,7],"first_turn":"PLAYER_1"},"timestamp":"2026-10-04T20:00:05Z"}`

MOVE (Client -> Server): Removes count stones from the chosen stack. This should only be considered if the player requesting it is the active player.
Payload: stack (int, zero-indexed, 0 <= stack <= 2, stack must be non-empty), count (int, 1 <= count <= min(3, stones in that stack))

Example: `{"msg_type":"MOVE","player_id":"PLAYER_1","payload":{"stack":2,"count":3},"timestamp":"2026-10-04T20:00:12Z"}`

STATE_UPDATE (Server -> Both): Sent after GAME_START and after every legal move.
Payload: stacks (int array), active_player (string, or null if the game ended/player left or crashed), last_move (object {by: string, stack: int, count: int}, or null), scores (object {PLAYER_1: int, PLAYER_2: int}, rounds won)

Example: `{"msg_type":"STATE_UPDATE","player_id":"SERVER","payload":{"stacks":[3,5,4],"active_player":"PLAYER_2","last_move":{"by":"PLAYER_1","stack":2,"count":3},"scores":{"PLAYER_1":0,"PLAYER_2":0}},"timestamp":"2026-10-04T20:00:13Z"}`

ERROR (Server -> Client): Rejects a bad message. Sent to the client that caused the error. Fatal errors will end the game.
Payload: code (string), message (string), fatal (boolean)
Non-fatal codes: MALFORMED_MESSAGE (message couldn't be decoded), OUT_OF_TURN (move was requested when it wasn't the player's turn), INVALID_MOVE (player tried to request an invalid move), WRONG_STATE (move couldn't be processed in this state, including while a match is paused for a reconnect)
Fatal codes: LOBBY_FULL (the lobby is full, or a paused match is holding the free seat for its dropped player), MESSAGE_TOO_BIG (the message exceeds 4096 bytes), NAME_TAKEN (the other player already uses that name). MALFORMED_MESSAGE is fatal when CONNECT has no valid name.

Example: `{"msg_type":"ERROR","player_id":"SERVER","payload":{"code":"OUT_OF_TURN","message":"It is PLAYER_1's turn.","fatal":false},"timestamp":"2026-10-04T20:00:20Z"}`

DISCONNECT (Client -> Server): The player is quitting on purpose. The client closes its socket right after sending.
Payload: none ({})

Example: `{"msg_type":"DISCONNECT","player_id":"PLAYER_1","payload":{},"timestamp":"2026-10-04T20:02:30Z"}`

GAME_OVER (Server -> Both): Announces the winner of the round. On a forfeit, it goes only to the remaining player.
Payload: winner (string role), reason (string: "LAST_OBJECT_TAKEN" or "FORFEIT"), scores (object), rematch_available (boolean)

Example: `{"msg_type":"GAME_OVER","player_id":"SERVER","payload":{"winner":"PLAYER_1","reason":"LAST_OBJECT_TAKEN","scores":{"PLAYER_1":1,"PLAYER_2":0},"rematch_available":true},"timestamp":"2026-10-04T20:01:55Z"}`

REMATCH (Client -> Server): Vote to play another round after GAME_OVER. If both accept, the server resets all stacks (or randomizes them if --random was passed at the start of the program) and sends GAME_START again with scores carried over. If either declines, both connections close.
Payload: accept (boolean)

Example: `{"msg_type":"REMATCH","player_id":"PLAYER_2","payload":{"accept":true},"timestamp":"2026-10-04T20:02:00Z"}`

STATE_RESUME (Server -> Returning client): Sent instead of GAME_START when a dropped player reconnects with the same name during the grace period. It carries everything the client needs to redraw the match and continue.
Payload: your_role (string), opponent (string), first_turn (string), stacks (int array), active_player (string), last_move (object or null), scores (object). Fields mean the same as in GAME_START and STATE_UPDATE.

Example: `{"msg_type":"STATE_RESUME","player_id":"SERVER","payload":{"your_role":"PLAYER_1","opponent":"PLAYER_2","stacks":[2,5,4],"first_turn":"PLAYER_1","active_player":"PLAYER_1","last_move":{"by":"PLAYER_2","stack":0,"count":1},"scores":{"PLAYER_1":0,"PLAYER_2":0}},"timestamp":"2026-12-06T20:00:30Z"}`

OPPONENT_DISCONNECTED (Server -> Remaining client): The opponent dropped abruptly mid-round. The match is paused, and moves are refused with ERROR WRONG_STATE until the opponent returns or the grace period ends.
Payload: player (string role), name (string), status (string, always "TEMPORARILY_DISCONNECTED"), grace_seconds (int)

Example: `{"msg_type":"OPPONENT_DISCONNECTED","player_id":"SERVER","payload":{"player":"PLAYER_1","name":"alice","status":"TEMPORARILY_DISCONNECTED","grace_seconds":60},"timestamp":"2026-12-06T20:00:10Z"}`

OPPONENT_RECONNECTED (Server -> Remaining client): The opponent is back. A STATE_UPDATE follows right after it, so the remaining client redraws the board and prompts if it is their turn.
Payload: player (string role), name (string)

Example: `{"msg_type":"OPPONENT_RECONNECTED","player_id":"SERVER","payload":{"player":"PLAYER_1","name":"alice"},"timestamp":"2026-12-06T20:00:30Z"}`

# Terminated Connections
Graceful path: When a player quits on purpose (types q at the move prompt), the client sends DISCONNECT, then closes its TCP socket with TCP FIN. The server marks the remaining player as the winner by forfeit, sends them GAME_OVER with reason "FORFEIT" and rematch_available false, and cleans up. No grace period applies, because the player chose to leave.

Abrupt drop: Anything that ends the connection without DISCONNECT, such as Ctrl+C in the client (which deliberately skips DISCONNECT), a killed process, or a closed terminal window. The server's receive loop sees one of:
- recv() returns b"" (EOF): the peer's OS closed the socket with a FIN. A client killed on Linux usually produces this.
- ConnectionResetError: the peer's OS answered with an RST, for example when unread data was still waiting as it died, or when a Windows client is killed.
- BrokenPipeError: the server tried to send() to a socket whose other end is already closed.
- ConnectionAbortedError: the connection was aborted by the local OS.
- TimeoutError: a send() stalled past the socket timeout.

Idle recv() timeouts are not drops. A player thinking about a move is normal, so the receive loop ignores them.

# Stateful Reconnection
1. An abrupt drop during PLAYER_TURN marks the player TEMPORARILY_DISCONNECTED and moves the server to WAITING_FOR_RECONNECT. The board, scores, active turn, last move, and both player names stay in memory. The remaining player is sent OPPONENT_DISCONNECTED.
2. The grace period is 60 seconds. The acceptance thread checks the deadline on every accept tick (once per second), so no extra timer thread is needed.
3. The dropped player reruns the client with the same --name. The new socket takes the free seat, its CONNECT carries the name, and the server matches it against the held seat. The returning client is sent STATE_RESUME; the remaining client is sent OPPONENT_RECONNECTED followed by STATE_UPDATE. The server returns to PLAYER_TURN and play continues from exactly where it stopped.
4. A CONNECT with any other name during the grace period gets fatal ERROR LOBBY_FULL, and the seat stays held.
5. If the grace period runs out, the remaining player wins by forfeit (GAME_OVER with reason FORFEIT) and returns to the lobby, the same as a graceful disconnect.
6. If the remaining player also leaves during the grace period, the match is discarded and the server returns to WAITING_FOR_PLAYERS.

Disconnects by state: In the lobby there is nothing to preserve, so the slot is simply freed. During GAME_OVER (the rematch vote), a disconnect ends the match and the other player goes back to the lobby. Only rounds in progress are held for reconnection.

Fatal errors: After sending a fatal: true ERROR the server closes that socket. Mid-round this counts as leaving on purpose, so the other player wins by forfeit.

```mermaid
sequenceDiagram
    autonumber
    actor C1 as Client 1 (alice)
    participant S as Game Server
    actor C2 as Client 2 (bob)

    Note over C1: Ctrl+C closes the socket without DISCONNECT
    C1--xS: FIN or RST
    Note over S: PLAYER_1 TEMPORARILY_DISCONNECTED<br>State WAITING_FOR_RECONNECT<br>Board, scores, turn held for 60s
    S-->>C2: OPPONENT_DISCONNECTED
    opt Client 2 tries to move while paused
        C2->>S: MOVE
        S-->>C2: ERROR WRONG_STATE
    end
    C1->>S: TCP connect, then CONNECT (name alice)
    Note over S: Name matches the held seat<br>State PLAYER_TURN
    S-->>C1: STATE_RESUME (role, board, scores, turn)
    S-->>C2: OPPONENT_RECONNECTED
    S-->>C2: STATE_UPDATE
```
