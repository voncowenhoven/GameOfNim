Exception names are Python's, matching the server implementation and protocol_blueprint.md.

A deliberate DISCONNECT always forfeits. An abrupt drop (EOF or a socket error) during a round instead pauses the match in WAITING_FOR_RECONNECT for a 60 second grace period, holding the board, scores, and turn until the player returns with the same name.

```mermaid
stateDiagram-v2
    [*] --> INIT

    INIT --> WAITING_FOR_PLAYERS : socket gets bound and starts listening

    WAITING_FOR_PLAYERS --> WAITING_FOR_PLAYERS : PLAYER_1 CONNECT / send LOBBY_WAIT
    WAITING_FOR_PLAYERS --> WAITING_FOR_PLAYERS : PLAYER_1 drops in lobby / free slot
    WAITING_FOR_PLAYERS --> WAITING_FOR_PLAYERS : CONNECT without a valid name / fatal ERROR MALFORMED_MESSAGE
    WAITING_FOR_PLAYERS --> WAITING_FOR_PLAYERS : CONNECT reusing the other player's name / fatal ERROR NAME_TAKEN
    WAITING_FOR_PLAYERS --> GAME_START : PLAYER_2 CONNECT

    GAME_START --> PLAYER_TURN : send GAME_START + STATE_UPDATE to both

    PLAYER_TURN --> PLAYER_TURN : MOVE from inactive player / ERROR OUT_OF_TURN
    PLAYER_TURN --> PLAYER_TURN : unreadable or otherwise garbage line / ERROR MALFORMED_MESSAGE
    PLAYER_TURN --> PLAYER_TURN : CONNECT or REMATCH mid-round / ERROR WRONG_STATE
    PLAYER_TURN --> PLAYER_TURN : MOVE with invalid stack or count / ERROR INVALID_MOVE, same player
    PLAYER_TURN --> PLAYER_TURN : legal MOVE but stones remain / STATE_UPDATE, switch turn
    PLAYER_TURN --> GAME_OVER : legal MOVE takes last stone / GAME_OVER LAST_OBJECT_TAKEN
    PLAYER_TURN --> GAME_OVER : DISCONNECT / forfeit
    PLAYER_TURN --> GAME_OVER : line over 4096 bytes / fatal ERROR MESSAGE_TOO_BIG
    PLAYER_TURN --> WAITING_FOR_RECONNECT : EOF, ConnectionResetError, BrokenPipeError, TimeoutError / player TEMPORARILY_DISCONNECTED, OPPONENT_DISCONNECTED

    WAITING_FOR_RECONNECT --> WAITING_FOR_RECONNECT : MOVE from remaining player / ERROR WRONG_STATE
    WAITING_FOR_RECONNECT --> WAITING_FOR_RECONNECT : CONNECT with a different name / fatal ERROR LOBBY_FULL
    WAITING_FOR_RECONNECT --> PLAYER_TURN : CONNECT with the dropped player's name / STATE_RESUME, OPPONENT_RECONNECTED, STATE_UPDATE
    WAITING_FOR_RECONNECT --> GAME_OVER : 60 second grace period expires / forfeit
    WAITING_FOR_RECONNECT --> CLEANUP : remaining player also leaves / discard match

    GAME_OVER --> GAME_START : both REMATCH accept
    GAME_OVER --> CLEANUP : any REMATCH decline / close both sockets
    GAME_OVER --> CLEANUP : forfeit / GAME_OVER FORFEIT to remaining player
    GAME_OVER --> CLEANUP : disconnect during rematch vote

    CLEANUP --> WAITING_FOR_PLAYERS
```
