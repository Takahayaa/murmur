"""Rule-based text cleanup: fillers, voice commands, lists, grammar.

Pure Python, no dependencies, runs in microseconds. Whisper already adds
most punctuation; this layer turns raw dictation into polished text.
"""
import re

FILLER_RE = re.compile(r"\b(?:u+m+|u+h+|u+h+m+|e+r+m+|er|a+h+|h+m+|m+h+m+|mm+)\b[,.]?\s*", re.I)
REPEAT_RE = re.compile(r"\b(\w+)(?:,? +\1\b)+", re.I)
SCRATCH_RE = re.compile(r"[,.!?]?\s*\b(?:scratch that|delete that|strike that)\b[,.!?]?\s*", re.I)

# Spoken layout commands. Whisper often wraps them in commas/periods.
def _cmd(words):
    return re.compile(r"[,.;:]?\s*\b(?:" + "|".join(words) + r")\b[,.;:]?\s*", re.I)

PARAGRAPH_RE = _cmd(["new paragraph", "next paragraph"])
NEWLINE_RE = _cmd(["new line", "next line", "line break"])
BULLET_RE = _cmd(["bullet point", "new bullet", "next bullet", "add bullet",
                  "new pointer", "next pointer", "add pointer", "add a pointer", "add a bullet"])

SPOKEN_PUNCT = [
    (r"question mark", "?"),
    (r"exclamation (?:mark|point)", "!"),
    (r"full stop", "."),
    (r"semicolon", ";"),
    (r"comma", ","),
    (r"(?:open|left) (?:paren|parenthesis|bracket)", " ("),
    (r"(?:close|right) (?:paren|parenthesis|bracket)", ")"),
]
SPOKEN_PUNCT_RE = [(re.compile(r"[,.]?\s*\b" + w + r"\b[,.!?]?", re.I), p) for w, p in SPOKEN_PUNCT]
TRAILING_PERIOD_RE = re.compile(r"[,.]?\s*\bperiod\b[.]?\s*$", re.I)

ORDINALS = {
    "first": 1, "firstly": 1, "one": 1, "number one": 1,
    "second": 2, "secondly": 2, "two": 2, "number two": 2,
    "third": 3, "thirdly": 3, "three": 3, "number three": 3,
    "fourth": 4, "fourthly": 4, "four": 4, "number four": 4,
    "fifth": 5, "fifthly": 5, "five": 5, "number five": 5,
    "sixth": 6, "six": 6, "number six": 6,
    "seventh": 7, "seven": 7, "number seven": 7,
    "eighth": 8, "eight": 8, "number eight": 8,
    "ninth": 9, "nine": 9, "number nine": 9,
    "tenth": 10, "ten": 10, "number ten": 10,
}
CLOSERS = {"finally", "lastly", "last", "and finally", "and lastly"}
_ord_words = sorted(list(ORDINALS) + list(CLOSERS), key=len, reverse=True)
ORDINAL_RE = re.compile(
    r"^(?P<m>" + "|".join(re.escape(w) for w in _ord_words) + r")\b(?:\s+(?:of all|point|step|thing))?\s*[,:.\-]?\s+(?P<rest>.+)$",
    re.I | re.S,
)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

BULLET_MARK = "\u0000B"  # internal placeholder, swapped for the bullet char at the end


def _remove_scratched(text):
    """'buy milk. scratch that. buy eggs' -> 'buy eggs'."""
    while True:
        m = SCRATCH_RE.search(text)
        if not m:
            return text
        before = text[: m.start()].rstrip(" ,.!?")
        cut = max(before.rfind(c) for c in ".!?\n")
        dropped = before[cut + 1:].lstrip()
        before = before[: cut + 1] if cut >= 0 else ""
        if dropped.startswith(BULLET_MARK):  # replacing a bullet -> keep it a bullet
            before += ("" if before.endswith("\n") else "\n") + BULLET_MARK
        text = (before + " " + text[m.end():]).strip()


def _cap_first(s):
    for i, ch in enumerate(s):
        if ch.isalpha():
            return s[:i] + ch.upper() + s[i + 1:]
        if ch.isdigit():
            return s
    return s


def _ensure_end(s):
    s = s.rstrip(" ,;")
    if s and s[-1] not in ".!?:)\"'":
        s += "."
    return s


def _grammar(line):
    line = re.sub(r"\bi\b", "I", line)
    line = re.sub(r"\bI'(m|ve|ll|d)\b", lambda m: "I'" + m.group(1).lower(), line, flags=re.I)
    line = re.sub(r"\s+([,.!?;:)])", r"\1", line)            # no space before punctuation
    line = re.sub(r"\(\s+", "(", line)
    line = re.sub(r"([,;:])\s*[,.;:]+", r"\1", line)          # ",." -> ","
    line = re.sub(r"(?<!\.)\.\.(?!\.)", ".", line)            # ".." -> "." (keep "...")
    line = re.sub(r"([.!?])[,.;:]+", r"\1", line)             # ".," -> "."
    line = re.sub(r"([,.!?;:])(?=[A-Za-z])", r"\1 ", line)    # space after punctuation
    line = re.sub(r"(?<=\d)[,.] (?=\d)", lambda m: m.group(0)[0], line)  # 3. 5 -> 3.5
    line = re.sub(r"[ \t]{2,}", " ", line).strip()
    # Capitalize sentence starts.
    line = re.sub(r"([.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), line)
    return _cap_first(line)


def _auto_lists(paragraph):
    """Turn 'First, x. Second, y. Finally, z.' into a numbered list."""
    sentences = [s for s in SENTENCE_SPLIT_RE.split(paragraph.strip()) if s]
    hits = [ORDINAL_RE.match(s) for s in sentences]
    marked = [i for i, h in enumerate(hits) if h and h.group("m").lower() not in CLOSERS]
    if len(marked) < 2:
        return paragraph
    # Require markers to count upward (1, 2, ...) so we don't catch random "one" sentences.
    nums = [ORDINALS[hits[i].group("m").lower()] for i in marked]
    if nums != list(range(nums[0], nums[0] + len(nums))) or nums[0] != 1:
        return paragraph

    first = marked[0]
    intro = " ".join(sentences[:first]).strip()
    items, n = [], 0
    for s, h in zip(sentences[first:], hits[first:]):
        if h and (h.group("m").lower() in ORDINALS or h.group("m").lower() in CLOSERS):
            n += 1
            items.append(f"{n}. " + _cap_first(h.group("rest").strip()))
        elif items:
            items[-1] += " " + s
    if intro:
        intro = re.sub(r"[.]$", ":", intro.rstrip())
        return intro + "\n" + "\n".join(items)
    return "\n".join(items)


# ---- self-corrections: "by thursday, no wait, friday" -> "by friday" -------------
BACKTRACK_RE = re.compile(
    r"[,.]?\s*\b(?:no,? wait|wait,? no|no no|sorry,? i meant|no,? i meant|oops,? i meant|"
    r"no,? sorry|actually,? no|i mean,? no)\b[,.]?\s*", re.I)


def _backtrack(text):
    for _ in range(10):
        m = BACKTRACK_RE.search(text)
        if not m:
            return text
        before, rest = text[: m.start()], text[m.end():]
        stop = re.search(r"[.!?,;\n]", rest)
        fix = rest[: stop.start()] if stop else rest
        n = len(fix.split())
        # Only the sentence/clause the correction belongs to can be edited.
        cut = max(before.rfind(c) for c in ".!?;\n")
        head, clause = before[: cut + 1], before[cut + 1:]
        words = clause.split()
        if 1 <= n <= 4 and len(words) >= n:
            clause = " ".join(words[:-n])          # swap the last n words for the fix
        else:
            clause = ""                             # long correction: redo the whole clause
        text = (head + " " + clause + " " + rest).strip()
    return text


# ---- code casing: "camel case user name" -> userName -----------------------------
CASE_RE = re.compile(
    r"\b(camel|snake|kebab|pascal|constant|screaming snake|dot|path) case\b[,:]?\s+"
    r"((?:[A-Za-z0-9']+[ ,]+){0,4}[A-Za-z0-9']+)(?=[.!?,;\n]|\s*$)", re.I)
CAPS_RE = re.compile(r"\ball caps\b[,:]?\s+((?:[A-Za-z0-9']+ ){0,4}[A-Za-z0-9']+)(?=[.!?,;\n]|\s*$)", re.I)


def _case(kind, words):
    w = [x.lower().replace("'", "") for x in re.split(r"[ ,]+", words.strip()) if x]
    kind = kind.lower()
    if kind == "camel":
        return w[0] + "".join(x.capitalize() for x in w[1:])
    if kind == "pascal":
        return "".join(x.capitalize() for x in w)
    if kind == "snake":
        return "_".join(w)
    if kind in ("constant", "screaming snake"):
        return "_".join(w).upper()
    if kind == "kebab":
        return "-".join(w)
    if kind == "dot":
        return ".".join(w)
    return "/".join(w)  # path


class _Protect:
    """Shield exact strings (code identifiers, snippets) from grammar fixes."""
    def __init__(self):
        self.items = []

    def __call__(self, s):
        self.items.append(s)
        return f"\u0001{len(self.items) - 1}\u0001"

    def restore(self, text):
        return re.sub(r"\u0001(\d+)\u0001", lambda m: self.items[int(m.group(1))], text)


def _apply_snippets(t, snippets, protect):
    if not snippets:
        return t
    keys = sorted(snippets, key=len, reverse=True)
    rx = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in keys) + r")\b[.!]?", re.I)
    lookup = {k.lower(): v for k, v in snippets.items()}
    return rx.sub(lambda m: protect(lookup[m.group(0).rstrip(".!").lower()]), t)


# ---- tone styles (rule-based; rules modelled on OpenWhispr's tone definitions) ----
CONTRACTIONS = {
    "i'm": "I am", "i'll": "I will", "i've": "I have", "i'd": "I would",
    "don't": "do not", "doesn't": "does not", "didn't": "did not", "can't": "cannot",
    "won't": "will not", "isn't": "is not", "aren't": "are not", "wasn't": "was not",
    "weren't": "were not", "haven't": "have not", "hasn't": "has not", "couldn't": "could not",
    "shouldn't": "should not", "wouldn't": "would not", "it's": "it is", "that's": "that is",
    "there's": "there is", "we're": "we are", "they're": "they are", "you're": "you are",
    "we'll": "we will", "you'll": "you will", "they'll": "they will", "we've": "we have",
}
CONTRACTION_RE = re.compile(r"\b(" + "|".join(re.escape(k) for k in CONTRACTIONS) + r")\b", re.I)


def _formal(text):
    def sentence(s):
        if s.rstrip().endswith("?"):
            return s  # "Don't you think?" must stay
        def rep(m):
            full = CONTRACTIONS[m.group(1).lower()]
            return full[0].upper() + full[1:] if m.group(1)[0].isupper() else full
        return CONTRACTION_RE.sub(rep, s)
    return "".join(sentence(s) for s in re.split(r"(?<=[.!?\n])", text))


def _drop_final_period(text):
    if re.search(r"(?<!\.)\.$", text) and not re.search(r"\n\s*(\d+\.|\S\s)", text):
        return text[:-1]
    return text


def _very_casual(text, keep):
    keep_l = {k.lower(): k for k in keep}
    def word(m):
        w = m.group(0)
        if w.lower() in keep_l:
            return keep_l[w.lower()]
        if len(w) > 1 and w.isupper():
            return w  # acronyms: API, NASA
        return "i" if w == "I" else w.lower()
    text = re.sub(r"[A-Za-z][A-Za-z']*", word, text)
    text = re.sub(r"(?<!\.)\.(?=\s|$)", "", text)  # drop sentence periods, keep "?" and "!"
    return text.replace(";", ",")


def apply_tone(text, tone, vocabulary=()):
    if tone == "formal":
        return _formal(text)
    if tone == "casual":
        return _drop_final_period(text.replace(";", ","))
    if tone == "very_casual":
        return _very_casual(text, vocabulary)
    return text


# ---- email layout: greeting and sign-off on their own lines -----------------------
GREETING_RE = re.compile(
    r"^((?:[Hh]i|[Hh]ey|[Hh]ello|[Dd]ear|[Gg]ood (?:morning|afternoon|evening))"
    r"(?: (?:all|team|everyone|[A-Z][\w'-]*)){0,3})[,.!]\s+(?=\S)")
SIGNOFF_RE = re.compile(
    r"\s*\b((?i:best regards|kind regards|warm regards|many thanks|thank you|thanks|best|"
    r"regards|cheers|sincerely|yours truly|talk soon)(?i: so much)?)[,.!]?\s+"
    r"([A-Z][\w'-]*(?: [A-Z][\w'-]*)?)\.?\s*$")


def email_layout(text):
    m = GREETING_RE.match(text)
    if m:
        text = m.group(1).strip() + ",\n\n" + _cap_first(text[m.end():])
    m = SIGNOFF_RE.search(text)
    if m and m.start() > 0:
        body = text[: m.start()].rstrip()
        text = f"{body}\n\n{m.group(1)},\n{m.group(2)}"
    return text


def format_text(text, cfg=None, category="other"):
    cfg = cfg or {}
    if not text or not text.strip():
        return ""
    t = " " + re.sub(r"\s+", " ", text).strip() + " "
    protect = _Protect()

    if cfg.get("remove_fillers", True):
        t = FILLER_RE.sub("", t)
    if cfg.get("code_casing", True):
        t = CASE_RE.sub(lambda m: protect(_case(m.group(1), m.group(2))), t)
        t = CAPS_RE.sub(lambda m: protect(m.group(1).upper()), t)
    t = _apply_snippets(t, cfg.get("snippets") or {}, protect)
    if cfg.get("scratch_that", True):
        t = _backtrack(t)

    if cfg.get("voice_commands", True):
        t = PARAGRAPH_RE.sub(". \n\n", t)
        t = BULLET_RE.sub(". \n" + BULLET_MARK + " ", t)
        t = NEWLINE_RE.sub(". \n", t)
    if cfg.get("scratch_that", True):
        t = _remove_scratched(t)
    if cfg.get("spoken_punctuation", True):
        for rx, p in SPOKEN_PUNCT_RE:
            t = rx.sub(p, t)
        t = TRAILING_PERIOD_RE.sub(".", t)
    if cfg.get("remove_fillers", True):
        t = REPEAT_RE.sub(r"\1", t)  # "the the" -> "the" (after commands, so "new line line" survives)

    paragraphs = []
    for para in re.split(r"\n\s*\n", t):
        lines = []
        for raw in para.split("\n"):
            line = raw.strip()
            if line.startswith(BULLET_MARK):
                body = line[len(BULLET_MARK):].strip(" .,")
                if body:
                    if lines and not lines[-1].startswith(BULLET_MARK) and lines[-1].endswith("."):
                        lines[-1] = lines[-1][:-1] + ":"
                    lines.append(BULLET_MARK + " " + _grammar(body).rstrip(","))
                continue
            line = line.strip(" ,")
            line = re.sub(r"^[.!?;:]+\s*", "", line)
            if not line.strip(" .,"):
                continue
            line = _grammar(line)
            if cfg.get("auto_lists", True):
                line = _auto_lists(line)
            lines.append("\n".join(_ensure_end(_grammar(l)) if not re.match(r"^\d+\. ", l) else
                                   _ensure_end(l) for l in line.split("\n")))
        if lines:
            paragraphs.append("\n".join(lines))

    out = "\n\n".join(paragraphs)
    out = out.replace(BULLET_MARK, cfg.get("bullet", "•"))
    if category == "email" and cfg.get("email_layout", True):
        out = email_layout(out)
    tones = cfg.get("tones") or {}
    out = apply_tone(out, tones.get(category, "normal"), cfg.get("vocabulary") or ())
    out = protect.restore(out.strip())
    # A dictation that is nothing but one snippet/identifier: insert it exactly.
    if len(protect.items) == 1 and out.rstrip(".!") == protect.items[0]:
        return protect.items[0]
    return out
