"""Sends the video of a device to a browser over WebRTC, exactly as the device encoded it.

WebRTC and not a plain stream, because a browser on another computer opens UI Match over http, where it
offers no other way to play live video without a delay."""
from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Callable
from fractions import Fraction

from aiortc import MediaStreamTrack, RTCConfiguration, RTCPeerConnection, RTCSessionDescription
from av import Packet

MICRO = Fraction(1, 1_000_000)
STILL_S = 1  # without a new packet: the screen does not change
REPEATS, AGAIN_S = 2, 15  # of the same picture; a browser that has it also asks, and then stops
BEHIND = 90  # packets; a browser that is this late starts again at a new key frame
LOCAL_NAME = re.compile(r"(a=candidate:\S+ \d+ \S+ \d+ )[\w-]+\.local(?= )")


class Video(MediaStreamTrack):
    kind = "video"

    def __init__(self, new_key_frame: Callable[[], None]):
        super().__init__()
        self._queue: asyncio.Queue[Packet] = asyncio.Queue()
        self._config, self._waiting, self._ask = b"", True, new_key_frame
        self._since_key: list[bytes] = []  # everything that makes up the present picture
        self._last, self._repeated, self._repeats, self._pts = 0.0, 0.0, 0, 0

    def feed(self, kind: str, data: bytes) -> None:
        if kind == "config":
            self._config = data
            return
        if self._queue.qsize() > BEHIND:
            self._queue = asyncio.Queue()
            self._waiting, self._since_key = True, []
            self._ask()
        if kind == "key":
            self._waiting, data = False, self._config + data
        if self._waiting:
            return
        if kind == "key":
            self._since_key = [data]
        elif 0 < len(self._since_key) < BEHIND:
            self._since_key.append(data)
        else:
            self._since_key = []  # too long to send again
        self._last, self._repeats = time.monotonic(), 0
        self._send(data)

    def shown(self) -> list[bytes]:
        """What makes up the present picture, from its key frame on."""
        return list(self._since_key)

    def repeat(self) -> bool:
        """Browsers ask for a key frame when nothing comes for some seconds, also when the screen just does not change.
        The same packets again are enough then, and leave the encoder of the device alone. False: only the device can help."""
        if not self._since_key or time.monotonic() - self._last < STILL_S:
            return False
        if time.monotonic() - self._repeated > AGAIN_S:
            self._repeats = 0  # it still asks, so it may really miss something
        if self._queue.empty() and self._repeats < REPEATS:
            self._repeats, self._repeated = self._repeats + 1, time.monotonic()
            for data in self._since_key:
                self._send(data)
        return True

    def _send(self, data: bytes) -> None:
        packet = Packet(data)
        # The clock of this computer: that of the device starts again when it restarts.
        # Never two packets at one time, or the browser takes them for one picture.
        self._pts = max(time.monotonic_ns() // 1000, self._pts + 1000)
        packet.pts, packet.time_base = self._pts, MICRO
        self._queue.put_nowait(packet)

    async def recv(self) -> Packet:
        while True:
            try:
                return await asyncio.wait_for(self._queue.get(), 1)
            except TimeoutError:
                pass  # `feed` may have replaced the queue


async def answer(offer: str, viewer: str, video: Video, new_key_frame: Callable[[], None]) -> tuple[RTCPeerConnection, str]:
    """The page only offers H.264, which is what the device sends. Browsers hide their address behind a .local name, which many networks cannot resolve, so `viewer` replaces it."""
    peer = RTCPeerConnection(RTCConfiguration(iceServers=[]))  # nothing leaves the network
    try:
        await peer.setRemoteDescription(RTCSessionDescription(LOCAL_NAME.sub(rf"\g<1>{viewer}", offer), "offer"))
        sender = peer.addTrack(video)
        sender._send_keyframe = new_key_frame  # the device encodes, so it must hear that the browser lost a picture
        await peer.setLocalDescription(await peer.createAnswer())
        return peer, peer.localDescription.sdp
    except BaseException:
        await peer.close()
        raise
