# =============================================================================
# SYNWAVE - src/synwave_sim/frame.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The frame between the compute module and the FPGA, and how the far end answers an order to arm.

The format is the one of SYNWAVE-CORE (`frame.json` here is a copy of its catalog), written again so that the shared
cases (`tests/contracts/frame-cases.json`) check two implementations against each other. The answer to
`ENGINE_ARM_REQUEST` follows the message engine of SYNWAVE-FPGA: the causes are the bits of `INHIBIT_REASON` without
bit 0, which is always set in a unit that is not armed. Sessions, sequences and repeated transactions are not modelled.
Nothing here sends, arms or reaches hardware.
"""
from __future__ import annotations

import json
import struct
from collections.abc import Iterable
from pathlib import Path
from typing import Any

CATALOG = json.loads(Path(__file__).with_name("frame.json").read_text(encoding="utf-8"))
MESSAGES = {message["id"]: message for message in CATALOG["messages"]}
IDS = {message["name"]: message["id"] for message in CATALOG["messages"]}
RESULTS = tuple(CATALOG["results"])
NO_FIELD = 0xFFFFFFFF
RESPONSE = CATALOG["flags"]["response"]
_HEADER = struct.Struct("<4sHHHHIIIQII")
_TRAILER = struct.Struct("<I")
# result, detail, sequence of the request, failing field, generation, reserved; then the arm identifier and the causes
_ARM_REPLY = struct.Struct("<HHIIIIII")

# Bits of INHIBIT_REASON, and the transmit conditions of the simulated equipment each one stands for.
NOT_ARMED, MUTE_MISMATCH = 1 << 0, 1 << 10
CAUSE_BITS = {
    "WATCHDOG_OK": 1 << 1, "CLOCKS_VALID": 1 << 2, "INTERLOCK_OK": 1 << 3, "DAC_READY": 1 << 4, "FPGA_READY": 1 << 5,
    "NO_LATCHED_FAULT": 1 << 6, "RF_PATH_VALID": 1 << 7, "REFERENCE_OK": 1 << 8, "COOLING_OK": 1 << 9,
}


def _table() -> tuple[int, ...]:
    found = []
    for value in range(256):
        for _ in range(8):
            value = (value >> 1) ^ (CATALOG["crc32c_reflected_polynomial"] if value & 1 else 0)
        found.append(value)
    return tuple(found)


_CRC = _table()


def crc32c(data: bytes) -> int:
    crc = 0xFFFFFFFF
    for byte in data:
        crc = (crc >> 8) ^ _CRC[(crc ^ byte) & 0xFF]
    return crc ^ 0xFFFFFFFF


class FrameError(Exception):
    """`answerable`: both CRCs are right, so the far end can answer with a refusal; otherwise the frame is dropped."""

    def __init__(self, result: str, answerable: bool = False) -> None:
        super().__init__(result)
        self.result, self.answerable = result, answerable


def _check(kind: int, flags: int, length: int) -> None:
    rule = MESSAGES.get(kind)
    if rule is None:
        raise FrameError("BAD_TYPE", True)
    if flags & ~sum(CATALOG["flags"].values()):
        raise FrameError("BAD_SCHEMA", True)
    size = rule["payload_bytes"]
    if length % 4 or (length < size if rule.get("data_follows") else length != size):
        raise FrameError("BAD_LENGTH", True)


def encode(kind: int, payload: bytes = b"", *, sequence: int = 0, transaction_id: int = 0, boot_id: int = 0,
           config_generation: int = 0, flags: int = 0) -> bytes:
    if len(payload) > CATALOG["max_payload_bytes"]:
        raise FrameError("BAD_LENGTH")
    _check(kind, flags, len(payload))
    fields = (CATALOG["magic"].encode("ascii"), CATALOG["protocol_major"], CATALOG["protocol_minor"], kind, flags,
              len(payload), sequence, transaction_id, boot_id, config_generation)
    header = _HEADER.pack(*fields, crc32c(_HEADER.pack(*fields, 0)))
    return header + payload + _TRAILER.pack(crc32c(header + payload))


def decode(frame: bytes) -> dict[str, Any]:
    """The order of the checks is part of the format: the first one that fails names the refusal."""
    head, tail, largest = CATALOG["header_bytes"], CATALOG["trailer_bytes"], CATALOG["max_payload_bytes"]
    if not head + tail <= len(frame) <= head + largest + tail:
        raise FrameError("BAD_LENGTH")
    magic, major, minor, kind, flags, length, sequence, transaction, boot, generation, crc = _HEADER.unpack_from(frame)
    if magic != CATALOG["magic"].encode("ascii"):
        raise FrameError("BAD_MAGIC")
    if crc32c(frame[:head - 4] + bytes(4)) != crc:
        raise FrameError("BAD_CRC")
    if length > largest or len(frame) != head + length + tail:
        raise FrameError("BAD_LENGTH")
    if crc32c(frame[:-tail]) != _TRAILER.unpack(frame[-tail:])[0]:
        raise FrameError("BAD_CRC")
    if major != CATALOG["protocol_major"]:
        raise FrameError("BAD_VERSION", True)
    _check(kind, flags, length)
    return {"message": MESSAGES[kind]["name"], "message_type": kind, "flags": flags, "minor": minor, "sequence": sequence,
            "transaction_id": transaction, "boot_id": boot, "config_generation": generation,
            "payload": frame[head:-tail]}


def inhibit_reason(blockers: Iterable[str], *, mute_mismatch: bool = False) -> int:
    """The register a unit that is not armed would read with these transmit conditions unmet."""
    bits = NOT_ARMED | (MUTE_MISMATCH if mute_mismatch else 0)
    for name in blockers:
        bits |= CAUSE_BITS.get(name, 0)
    return bits


def arm_causes(reason: int) -> int:
    """What a reply to an order to arm names: every bit but the one that only says "not armed"."""
    return reason & 0xFFFFFFFF & ~NOT_ARMED


def cause_result(causes: int) -> str:
    """The result code of those causes; the first of the list wins."""
    if not causes:
        return "OK"
    for bit, result in ((6, "FAULT_LATCHED"), (3, "INTERLOCK_ACTIVE"), (2, "CLOCK_UNLOCKED"), (8, "EXTERNAL_REF_REQUIRED")):
        if causes & (1 << bit):
            return result
    return "NOT_READY"


def arm_reply(request: bytes, *, reason: int, generation: int, sequence: int, armed: bool = False,
              over_ceiling: bool = False) -> bytes:
    """The `ENGINE_ARM_REPLY` of a far end with that register, generation and arm state. `sequence` is its own.

    Only an answer is made: the caller's state is not changed. `arm_id` is the transaction of an accepted order, else 0.
    """
    asked = decode(request)
    if asked["message"] != "ENGINE_ARM_REQUEST":
        raise ValueError("not an order to arm")
    validity_ms, reserved = struct.unpack("<II", asked["payload"])
    causes = arm_causes(reason)
    result = cause_result(causes)
    if result == "OK":
        if validity_ms == 0 or reserved or over_ceiling:
            result = "OUT_OF_RANGE"
        elif generation == 0:
            result = "NOT_READY"
        elif asked["config_generation"] != generation:
            result = "STALE_CONTEXT"
        elif armed:
            result = "BAD_STATE"
    arm_id = asked["transaction_id"] if result == "OK" else 0
    payload = _ARM_REPLY.pack(RESULTS.index(result), 0, asked["sequence"], NO_FIELD, generation, 0, arm_id, causes)
    return encode(IDS["ENGINE_ARM_REPLY"], payload, sequence=sequence, transaction_id=asked["transaction_id"],
                  boot_id=asked["boot_id"], config_generation=generation, flags=RESPONSE)


def read_arm_reply(frame: bytes) -> dict[str, Any]:
    found = decode(frame)
    if found["message"] != "ENGINE_ARM_REPLY":
        raise ValueError("not a reply to an order to arm")
    result, detail, request_sequence, failing, generation, _, arm_id, causes = _ARM_REPLY.unpack(found["payload"])
    return {"result": RESULTS[result], "detail": detail, "request_sequence": request_sequence, "failing_field": failing,
            "generation": generation, "arm_id": arm_id, "causes": causes}
