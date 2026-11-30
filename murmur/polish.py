"""Optional: AI grammar pass with a tiny local LLM through Ollama.

Off by default. Standard library only. Tiny models (350M) are fast (~0.1 s)
but unreliable: they sometimes answer the text, drop sentences or swap words.
So every result goes through `is_safe_edit`, which only accepts edits that keep
all of the speaker's real words; anything else falls back to the rule-based
text. Worst case you get the rule-based output, never a changed meaning.
"""
import difflib
import json
import re
import threading
import urllib.request

DEFAULT_MODEL = "hf.co/LiquidAI/LFM2.5-350M-GGUF:Q8_0"  # ~380 MB on disk, ~440 MB loaded

SYSTEM = ("Rewrite the text below with correct grammar and punctuation. "
          "Remove only filler words. Do not add, remove or answer anything.")

FILLERS = {"um", "uh", "uhm", "er", "erm", "ah", "hmm", "like", "so", "well", "basically"}
FILLER_PAIRS = {("you", "know"), ("i", "mean")}
NUMBER_WORDS = {"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
                "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty", "fifty",
                "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million",
                "first", "second", "third", "fourth", "fifth", "tenth", "fifteenth",
                "twentieth", "thirtieth", "dollars", "dollar", "percent", "am", "pm", "o'clock"}
# Grammar fixes may swap a word for another form of the same word, nothing else.
FORM_GROUPS = [
    {"was", "were"}, {"is", "are", "am", "be"}, {"has", "have", "had"}, {"do", "does", "did"},
    {"a", "an", "the"}, {"me", "i"}, {"him", "he"}, {"her", "she"}, {"them", "they"},
    {"us", "we"}, {"who", "whom"}, {"its", "it's"}, {"your", "you're"},
    {"their", "there", "they're"}, {"then", "than"}, {"to", "too"}, {"less", "fewer"},
]


def _same_word(x, y):
    if any(x in g and y in g for g in FORM_GROUPS):
        return True
    # inflections of one stem: go/goes/going, write/wrote/written, run/ran
    stem = min(len(x), len(y), 4) - 1
    return stem >= 2 and x[:stem] == y[:stem] and difflib.SequenceMatcher(None, x, y).ratio() >= 0.6
ANSWER_OPENERS = {"sure", "yes", "okay", "ok", "certainly", "here", "of", "absolutely", "no"}


def _words(s):
    return re.findall(r"[a-z0-9']+", s.lower())


def _numberish(w):
    return w in NUMBER_WORDS or bool(re.fullmatch(r"[\d:.,$%']+(?:st|nd|rd|th|s)?|\$?\d.*", w))


def is_safe_edit(src, out):
    """True if `out` only removes fillers/repeats, fixes form, or rewrites numbers."""
    a, b = _words(src), _words(out)
    if not b:
        return False
    if b[0] in ANSWER_OPENERS and b[0] not in a[:2]:
        return False  # "Sure, ..." -> the model answered
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    added = 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        removed, inserted = a[i1:i2], b[j1:j2]
        if op == "replace" and len(removed) == len(inserted) and all(
                _same_word(x, y) or (_numberish(x) and _numberish(y)) for x, y in zip(removed, inserted)):
            added += sum(not (_numberish(x) and _numberish(y)) for x, y in zip(removed, inserted))
            continue  # grammar form swap (was->were, me->I) or number rewrite
        k = 0
        while k < len(removed):
            if tuple(removed[k:k + 2]) in FILLER_PAIRS:
                k += 2
                continue
            w = removed[k]
            prev = a[i1 + k - 1] if i1 + k > 0 else None
            if not (w in FILLERS or _numberish(w) or w == prev):
                return False  # a real word was dropped or replaced
            k += 1
        for w in inserted:
            if not _numberish(w):
                added += 1
    return added <= max(2, len(a) // 8)  # a few small grammar edits at most


class Polisher:
    def __init__(self, model=DEFAULT_MODEL, url="http://127.0.0.1:11434", timeout=4.0,
                 keep_alive="30m", vocabulary=()):
        # 127.0.0.1, not "localhost": on Windows localhost tries IPv6 first and
        # wastes ~2 s on every request.
        self.model = model
        self.url = url.replace("localhost", "127.0.0.1").rstrip("/") + "/api/generate"
        self.timeout = timeout
        self.keep_alive = keep_alive
        self.system = SYSTEM
        if vocabulary:
            self.system += " Spell these exactly: " + ", ".join(vocabulary) + "."

    def _request(self, text, timeout):
        body = json.dumps({
            "model": self.model, "system": self.system,
            "prompt": f"Text:\n{text}\n\nCorrected text:",
            "stream": False, "keep_alive": self.keep_alive,
            # Small context: the default 32k context more than doubles RAM and load time.
            "options": {"temperature": 0, "num_ctx": 2048,
                        "num_predict": int(len(text.split()) * 2.5) + 16},
        }).encode()
        req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read()).get("response", "")

    def warmup(self):
        """Load the model in the background so the first dictation isn't slow."""
        def run():
            try:
                self._request("hello", timeout=60)
                print("[polish] model loaded", flush=True)
            except Exception as e:
                print(f"[polish] not available ({e}); using rule-based text", flush=True)
        threading.Thread(target=run, daemon=True).start()

    def polish(self, text):
        if len(text.split()) < 3 or "\n" in text:
            return text  # nothing to gain on tiny texts; keep list/email layout intact
        try:
            out = self._request(text, self.timeout)
        except Exception as e:  # never lose or delay the user's dictation
            print(f"[polish] skipped: {e}")
            return text
        out = re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip().strip('"')
        if not is_safe_edit(text, out):
            print(f"[polish] rejected unsafe edit: {out[:80]!r}")
            return text
        return out
