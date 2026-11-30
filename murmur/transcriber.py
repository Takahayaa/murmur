"""Local speech recognition with faster-whisper (CTranslate2, int8 on CPU).

Quality tricks that cost almost nothing:
  * speech check with Silero VAD -> skip silence instead of letting Whisper invent text
  * gain normalisation -> quiet / far mics read like close ones
  * silence padding -> Whisper stops mangling the first word ("Hey team" -> "18")
  * beam search 5 -> fewer substitutions for ~10% more time
  * vocabulary as hotwords + prompt, and recent dictation as context
  * drop segments Whisper itself marks as probable non-speech
"""
import re
import time
import wave

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.vad import VadOptions, get_speech_timestamps

SR = 16000
STYLE_PROMPT = "Hello. Here's a clear, well-punctuated sentence, written with proper grammar."

# Phrases Whisper is known to hallucinate on noise/silence.
HALLUCINATIONS = re.compile(
    r"^\W*(thank you( (so|very) much)?( for watching)?|thanks for watching|"
    r"please subscribe|subtitles by.*|you|bye|\.+)\W*$", re.I)


def load_wav(path, target_sr=SR):
    """Read a PCM .wav into mono float32 @16 kHz without needing ffmpeg/PyAV."""
    with wave.open(str(path), "rb") as w:
        sr, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    dtype = {1: np.uint8, 2: np.int16, 4: np.int32}[width]
    a = np.frombuffer(raw, dtype=dtype).astype(np.float32)
    if width == 1:
        a = (a - 128) / 128
    else:
        a /= float(2 ** (8 * width - 1))
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    if sr != target_sr:
        n = int(len(a) * target_sr / sr)
        a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)
    return a


def normalize(a, target=0.5, max_gain=20.0):
    a = a - np.mean(a)  # remove DC offset some cheap mics have
    peak = np.percentile(np.abs(a), 99.9) if len(a) else 0
    if peak < 1e-4:
        return a.astype(np.float32)
    return np.clip(a * min(target / peak, max_gain), -1, 1).astype(np.float32)


class Transcriber:
    def __init__(self, model="base.en", device="cpu", compute_type="int8",
                 cpu_threads=4, language="en", beam_size=5, vocabulary=None,
                 use_context=True, context_timeout=120):
        self.model = WhisperModel(model, device=device, compute_type=compute_type,
                                  cpu_threads=cpu_threads)
        self.language = language if not model.endswith(".en") else "en"
        self.beam_size = beam_size
        self.vocabulary = list(vocabulary or [])
        self.use_context = use_context
        self.context_timeout = context_timeout
        self._last_text, self._last_time = "", 0.0
        self._vad = VadOptions(threshold=0.35, min_speech_duration_ms=120,
                               min_silence_duration_ms=300, speech_pad_ms=200)

    def _prompt(self):
        p = STYLE_PROMPT
        if self.vocabulary:
            p += " Names and terms: " + ", ".join(self.vocabulary) + "."
        if (self.use_context and self._last_text
                and time.time() - self._last_time < self.context_timeout):
            p += " " + self._last_text[-200:]
        return p

    def warmup(self):
        self.model.transcribe(np.zeros(SR, np.float32), beam_size=1, language=self.language)

    def has_speech(self, audio):
        return bool(get_speech_timestamps(audio, self._vad))

    def transcribe(self, audio):
        """audio: float32 numpy array @16 kHz, or a path to a .wav / audio file."""
        if isinstance(audio, str):
            audio = load_wav(audio) if audio.lower().endswith(".wav") else audio
        if isinstance(audio, np.ndarray):
            audio = normalize(audio)
            if not self.has_speech(audio):
                return ""
            pad = np.zeros(int(0.4 * SR), np.float32)
            audio = np.concatenate([pad, audio, pad])

        segments, _ = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=self.beam_size,
            vad_filter=False,               # we already checked; VAD trimming clips word starts
            initial_prompt=self._prompt(),
            hotwords=", ".join(self.vocabulary) or None,
            condition_on_previous_text=False,
            without_timestamps=True,
            temperature=[0.0, 0.2, 0.4],    # retry warmer only if decoding looks broken
            compression_ratio_threshold=2.2,  # catches "sounds good sounds good sounds good"
            no_repeat_ngram_size=0,
        )
        parts, doubtful = [], False
        for s in segments:
            if s.no_speech_prob > 0.6 and s.avg_logprob <= -1.0:
                continue  # Whisper's own no-speech rule (same thresholds as openai/whisper)
            doubtful |= s.no_speech_prob > 0.25 or s.avg_logprob < -0.7
            parts.append(s.text.strip())
        text = " ".join(parts).strip()
        if doubtful and HALLUCINATIONS.match(text):
            return ""  # a real, clearly spoken "Thank you." still gets through
        if text:
            self._last_text, self._last_time = text, time.time()
        return text
