from fastapi import WebSocket


class ConnectionManager:
    def __init__(self):
        self.conns = {}  # meeting_id -> list of websockets

    async def connect(self, ws, mtg_id):
        await ws.accept()

        if mtg_id not in self.conns:
            self.conns[mtg_id] = []

        self.conns[mtg_id].append(ws)

    def disconnect(self, ws, mtg_id):
        if mtg_id in self.conns:
            if ws in self.conns[mtg_id]:
                self.conns[mtg_id].remove(ws)

            if not self.conns[mtg_id]:
                del self.conns[mtg_id]

    async def broadcast_to_meeting(self, mtg_id, msg):
        if mtg_id not in self.conns:
            return

        conns = list(self.conns[mtg_id])

        dead = []
        for conn in conns:
            try:
                await conn.send_json(msg)
            except Exception:
                dead.append(conn)

        # cleanup dead connections
        for conn in dead:
            self.disconnect(conn, mtg_id)

    async def send_personal_message(self, msg, ws):
        try:
            await ws.send_json(msg)
        except:
            pass  # already closed
