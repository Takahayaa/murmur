"""Microphone capture with pre-roll and tail.

Opening a mic stream takes ~100-200 ms, which chops the first word if we only
open it on key press. With keep_open=True the stream runs continuously into a
tiny ring buffer (costs well under 1% CPU) and we keep the last `preroll`
seconds before the key press. After release we record `tail` seconds more so
the last word isn't clipped.
"""
import collections
import threading
import time

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000  # what Whisper expects
BLOCK = 800          # 50 ms


class Recorder:
    def __init__(self, device=None, keep_open=True, preroll=0.4, tail=0.25):
        self.device = device
        self.keep_open = keep_open
        self.tail = tail
        self._ring = collections.deque(maxlen=max(1, int(preroll * SAMPLE_RATE / BLOCK)))
        self._chunks = []
        self._recording = False
        self._stream = None
        self._lock = threading.Lock()
        if keep_open:
            self._open()

    def _open(self):
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32", device=self.device,
            callback=self._callback, blocksize=BLOCK, latency="low",
        )
        self._stream.start()

    def _close(self):
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def _callback(self, indata, frames, time_info, status):
        block = indata[:, 0].copy()
        with self._lock:
            if self._recording:
                self._chunks.append(block)
            else:
                self._ring.append(block)

    @property
    def recording(self):
        return self._recording

    def start(self):
        if self._recording:
            return
        with self._lock:
            self._chunks = list(self._ring)  # pre-roll: audio from just before the key press
            self._ring.clear()
            self._recording = True
        if not self.keep_open:
            self._open()

    def stop(self):
        """Stop recording and return mono float32 audio at 16 kHz."""
        if not self._recording:
            return np.zeros(0, dtype=np.float32)
        time.sleep(self.tail)  # catch the end of the last word
        with self._lock:
            self._recording = False
            chunks, self._chunks = self._chunks, []
        if not self.keep_open:
            self._close()
        return np.concatenate(chunks) if chunks else np.zeros(0, np.float32)

    def close(self):
        self._close()
