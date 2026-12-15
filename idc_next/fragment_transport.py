"""Bounded fragment transport for an in-memory fictional holder.

Implements the ISO 18013-5 BLE continuation/final byte convention. No
hardware connection, real attribute requests or credentials are accepted.
"""
from __future__ import annotations

import asyncio

MAX_MESSAGE = 65536


def fragment(message: bytes, *, capacity: int = 20) -> tuple[bytes, ...]:
    if type(capacity) is not int or not 2 <= capacity <= 512:
        raise ValueError("invalid_fragment_capacity")
    if not isinstance(message, bytes) or not 1 <= len(message) <= MAX_MESSAGE:
        raise ValueError("invalid_message_size")
    size = capacity - 1
    return tuple(
        bytes([int(offset + size < len(message))]) + message[offset:offset + size]
        for offset in range(0, len(message), size)
    )


class Assembly:
    def __init__(self, *, limit: int = MAX_MESSAGE):
        if type(limit) is not int or not 1 <= limit <= MAX_MESSAGE:
            raise ValueError("invalid_message_limit")
        self.limit = limit
        self._buffer = bytearray()
        self._closed = False

    def feed(self, frame: bytes) -> bytes | None:
        if self._closed:
            raise ValueError("assembly_closed")
        if (not isinstance(frame, bytes) or not 2 <= len(frame) <= 512
                or frame[0] not in (0, 1) or len(self._buffer) + len(frame) - 1 > self.limit):
            self.abort()
            raise ValueError("invalid_fragment")
        self._buffer.extend(frame[1:])
        if frame[0] == 1:
            return None
        message = bytes(self._buffer)
        self.abort()
        return message

    def abort(self) -> None:
        self._buffer.clear()
        self._closed = True


async def receive(queue: asyncio.Queue, *, timeout: float = 1.0) -> bytes:
    """Apply one deadline to the entire message, not each fragment."""
    if not 0 < timeout <= 30:
        raise ValueError("invalid_message_timeout")
    assembly = Assembly()

    async def consume():
        while True:
            frame = await queue.get()
            if frame is None:
                raise ConnectionError("synthetic_link_closed")
            message = assembly.feed(frame)
            if message is not None:
                return message

    try:
        return await asyncio.wait_for(consume(), timeout)
    finally:
        assembly.abort()


async def simulate_fragmented_exchange(*, consent: bool) -> dict[str, object]:
    """Two in-memory queues and fresh crypto; no actual radio traffic."""
    import cbor2
    from session_crypto import _fixture, _holder, _reader, decode

    holder_key, engagement, raw = _fixture()
    reader_public, reader = _reader(raw)
    holder = _holder(holder_key, engagement, reader_public)
    outgoing, incoming = asyncio.Queue(), asyncio.Queue()
    request = {"lab": "request", "fields": ["demo"]}
    packet = cbor2.dumps({
        "eReaderKey": cbor2.CBORTag(24, reader_public),
        "data": reader.seal(cbor2.dumps(request)),
    })
    request_frames = fragment(packet)
    for part in request_frames:
        outgoing.put_nowait(part)

    response = {"lab": "response", "demo": "FICTICIO"} if consent is True else {"lab": "denied"}

    async def holder_task():
        envelope = decode(await receive(outgoing))
        if envelope["eReaderKey"].value != reader_public:
            raise ValueError("fixture_key_mismatch")
        if decode(holder.open(envelope["data"])) != request:
            raise ValueError("fixture_request_mismatch")
        reply = cbor2.dumps({"data": holder.seal(cbor2.dumps(response))})
        frames = fragment(reply)
        for part in frames:
            incoming.put_nowait(part)
        return len(frames)

    count = await holder_task()
    reply = decode(await receive(incoming))
    if decode(reader.open(reply["data"])) != response:
        raise ValueError("fixture_response_mismatch")
    return {
        "source": "synthetic_fragmented_memory_link",
        "request_fragments": len(request_frames),
        "response_fragments": count,
        "request_authenticated": True,
        "response_authenticated": True,
        "simulated_disclosure": consent is True,
        "physical_ble_exchange": False,
        "real_attributes_received": False,
        "verified_identity": False,
        "production_write_allowed": False,
        "status": "fragmented_session_ok" if consent is True else "fragmented_disclosure_denied",
    }
