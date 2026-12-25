import asyncio
import logging

from fastapi import WebSocket


LOGGER = logging.getLogger("entrochat.messaging.websocket")


class ConnectionManager:
    def __init__(self) -> None:
        # conversation_id -> {websocket -> participant_identity}
        # participant_identity can be "user_id" (legacy) or "user_id:device_id" (E2EE)
        self._rooms: dict[str, dict[WebSocket, str]] = {}
        self._lock = asyncio.Lock()

    async def connect(
        self,
        websocket: WebSocket,
        conversation_id: str,
        participant_id: str,
    ) -> None:
        await websocket.accept()
        async with self._lock:
            self._rooms.setdefault(conversation_id, {})[websocket] = participant_id

    async def disconnect(self, websocket: WebSocket, conversation_id: str) -> None:
        async with self._lock:
            room = self._rooms.get(conversation_id)
            if room is None:
                return
            room.pop(websocket, None)
            if not room:
                self._rooms.pop(conversation_id, None)

    async def disconnect_participant(
        self,
        conversation_id: str,
        participant_id: str,
    ) -> None:
        """Disconnect all sockets for a participant (legacy: by user_id)."""
        async with self._lock:
            sockets = [
                socket
                for socket, identity in self._rooms.get(conversation_id, {}).items()
                if identity == participant_id or identity.startswith(f"{participant_id}:")
            ]
        for socket in sockets:
            try:
                await socket.close(code=1008, reason="membership_left")
            except Exception:
                LOGGER.debug("WebSocket was unavailable while removing a member")
            finally:
                await self.disconnect(socket, conversation_id)

    async def disconnect_device(
        self,
        conversation_id: str,
        user_id: str,
        device_id: int,
    ) -> None:
        """Disconnect a specific device."""
        device_identity = f"{user_id}:{device_id}"
        async with self._lock:
            sockets = [
                socket
                for socket, identity in self._rooms.get(conversation_id, {}).items()
                if identity == device_identity
            ]
        for socket in sockets:
            try:
                await socket.close(code=1008, reason="device_removed")
            except Exception:
                LOGGER.debug("WebSocket was unavailable while removing a device")
            finally:
                await self.disconnect(socket, conversation_id)

    async def broadcast(
        self,
        conversation_id: str,
        payload: dict,
        exclude: WebSocket | None = None,
    ) -> None:
        async with self._lock:
            sockets = [
                socket
                for socket in self._rooms.get(conversation_id, {})
                if socket is not exclude
            ]
        for socket in sockets:
            try:
                await socket.send_json(payload)
            except Exception:
                LOGGER.exception("WebSocket delivery failed; removing connection")
                await self.disconnect(socket, conversation_id)

    async def broadcast_to_user(
        self,
        conversation_id: str,
        user_id: str,
        payload: dict,
    ) -> None:
        """Broadcast to all devices of a specific user."""
        async with self._lock:
            sockets = [
                socket
                for socket, identity in self._rooms.get(conversation_id, {}).items()
                if identity == user_id or identity.startswith(f"{user_id}:")
            ]
        for socket in sockets:
            try:
                await socket.send_json(payload)
            except Exception:
                LOGGER.exception("WebSocket delivery failed; removing connection")
                await self.disconnect(socket, conversation_id)

    async def broadcast_to_device(
        self,
        conversation_id: str,
        user_id: str,
        device_id: int,
        payload: dict,
    ) -> None:
        """Broadcast to a specific device."""
        device_identity = f"{user_id}:{device_id}"
        async with self._lock:
            sockets = [
                socket
                for socket, identity in self._rooms.get(conversation_id, {}).items()
                if identity == device_identity
            ]
        for socket in sockets:
            try:
                await socket.send_json(payload)
            except Exception:
                LOGGER.exception("WebSocket delivery failed; removing connection")
                await self.disconnect(socket, conversation_id)

    async def close_all(self) -> None:
        async with self._lock:
            sockets = [
                (conversation_id, socket)
                for conversation_id, room in self._rooms.items()
                for socket in room
            ]
        for conversation_id, socket in sockets:
            try:
                await socket.close(code=1001, reason="server_shutdown")
            except Exception:
                LOGGER.debug("WebSocket was unavailable during server shutdown")
            finally:
                await self.disconnect(socket, conversation_id)
