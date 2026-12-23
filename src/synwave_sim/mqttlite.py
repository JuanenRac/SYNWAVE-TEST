# =============================================================================
# SYNWAVE - src/synwave_sim/mqttlite.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The little of MQTT 3.1.1 that tests need, without dependencies: a publisher (no subscriptions, QoS 0 and 1) and a
broker that only takes publications and keeps them. For tests on this computer; no users and no TLS."""
from __future__ import annotations

import socket
import socketserver
import struct
import threading
from typing import NamedTuple

LIMIT = 1_000_000


class Message(NamedTuple):
    topic: str
    payload: bytes
    qos: int
    retain: bool


def _text(value: str | bytes) -> bytes:
    data = value.encode() if isinstance(value, str) else value
    return struct.pack("!H", len(data)) + data


def _packet(first: int, body: bytes) -> bytes:
    length, encoded = len(body), bytearray()
    while True:
        byte, length = length % 128, length // 128
        encoded.append(byte | (128 if length else 0))
        if not length:
            return bytes([first]) + bytes(encoded) + body


def _exactly(sock: socket.socket, count: int) -> bytes:
    data = b""
    while len(data) < count:
        piece = sock.recv(count - len(data))
        if not piece:
            raise ConnectionError("the connection closed")
        data += piece
    return data


def _read(sock: socket.socket) -> tuple[int, bytes]:
    first = _exactly(sock, 1)[0]
    length = 0
    for shift in range(0, 28, 7):
        byte = _exactly(sock, 1)[0]
        length |= (byte & 127) << shift
        if not byte & 128:
            break
    if length > LIMIT:
        raise ConnectionError("a packet too large")
    return first, _exactly(sock, length)


class Publisher:
    def __init__(self, host: str, port: int, client_id: str, will: Message | None = None, timeout: float = 5.0) -> None:
        self._socket = socket.create_connection((host, port), timeout=timeout)
        self._packet_id = 0
        flags = 0x02 if will is None else 0x02 | 0x04 | (will.qos << 3) | (0x20 if will.retain else 0)
        body = _text("MQTT") + bytes([4, flags]) + struct.pack("!H", 0) + _text(client_id)
        if will is not None:
            body += _text(will.topic) + _text(will.payload)
        self._socket.sendall(_packet(0x10, body))
        first, answer = _read(self._socket)
        if first != 0x20 or answer[1:2] != b"\x00":
            raise ConnectionError("the broker refused the connection")

    def publish(self, topic: str, payload: bytes, *, qos: int = 0, retain: bool = False) -> None:
        body = _text(topic)
        if qos:
            self._packet_id = self._packet_id % 65535 + 1
            body += struct.pack("!H", self._packet_id)
        self._socket.sendall(_packet(0x30 | (qos << 1) | int(retain), body + payload))
        if qos:
            first, answer = _read(self._socket)
            if first != 0x40 or answer != struct.pack("!H", self._packet_id):
                raise ConnectionError("the publication was not acknowledged")

    def close(self) -> None:
        try:
            self._socket.sendall(_packet(0xE0, b""))
        finally:
            self._socket.close()


class _Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        try:
            while True:
                first, body = _read(self.request)
                kind = first >> 4
                if kind == 1:
                    self.request.sendall(_packet(0x20, b"\x00\x00"))
                elif kind == 3:
                    size = struct.unpack("!H", body[:2])[0]
                    topic, rest, qos = body[2:2 + size].decode(), body[2 + size:], (first >> 1) & 3
                    if qos:
                        self.request.sendall(_packet(0x40, rest[:2]))
                        rest = rest[2:]
                    with self.server.lock:
                        self.server.messages.append(Message(topic, rest, qos, bool(first & 1)))
                elif kind == 12:
                    self.request.sendall(_packet(0xD0, b""))
                else:  # disconnect, or anything this broker does not take
                    return
        except (ConnectionError, OSError):
            return


class Broker(socketserver.ThreadingTCPServer):
    """Listens on 127.0.0.1 and a free port. `messages` holds what was published."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.messages: list[Message] = []
        self.lock = threading.Lock()
        threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()

    @property
    def port(self) -> int:
        return self.server_address[1]

    def on(self, topic: str) -> list[Message]:
        with self.lock:
            return [m for m in self.messages if m.topic == topic]

    def close(self) -> None:
        self.shutdown()
        self.server_close()
