"""Deterministic Clean formatting, spoken repairs, snippets, personal dictionary, and AI Polish."""

from __future__ import annotations

import re

from heynova.llm import LocalLLM

_FILLERS = re.compile(r"\b(?:um+|uh+|er+|ah+)\b[\s,]*", re.IGNORECASE)
_SPOKEN_PUNCTUATION = [
    (re.compile(r"\bnew line\b", re.IGNORECASE), "\n"),
    (re.compile(r"\bnew paragraph\b", re.IGNORECASE), "\n\n"),
    (re.compile(r"\bquestion mark\b", re.IGNORECASE), "?"),
    (re.compile(r"\bexclamation mark\b", re.IGNORECASE), "!"),
    (re.compile(r"\bexclamation point\b", re.IGNORECASE), "!"),
    (re.compile(r"\bcomma\b", re.IGNORECASE), ","),
    (re.compile(r"\bperiod\b", re.IGNORECASE), "."),
    (re.compile(r"\bfull stop\b", re.IGNORECASE), "."),
]
_REPAIR_MARKERS = re.compile(
    r"\b(?:scratch that|no,? i mean|make that)\b|(?:[,.]\s*actually(?:,\s*|\s+))",
    re.IGNORECASE,
)


def detect_app_style(window_title: str, custom_styles: dict[str, str] | None = None) -> str:
    low = window_title.lower()
    if custom_styles:
        for app_kw, style_val in custom_styles.items():
            if app_kw and app_kw.lower() in low and style_val in {"casual", "formal", "code", "neutral"}:
                return style_val
    if any(
        k in low
        for k in (
            "visual studio code",
            "vscode",
            "cursor",
            "windsurf",
            "terminal",
            "powershell",
            "cmd",
            "pycharm",
            "intellij",
            "neovim",
            "sublime",
            "jupyter",
        )
    ):
        return "code"
    if any(k in low for k in ("discord", "whatsapp", "slack", "telegram", "messages", "messenger")):
        return "casual"
    if any(k in low for k in ("outlook", "gmail", "word", "docs", "notion", "linear", "teams")):
        return "formal"
    return "neutral"


def apply_dictionary(text: str, dictionary: dict[str, str] | None) -> str:
    if not dictionary:
        return text
    out = text
    for wrong, right in dictionary.items():
        if wrong:
            out = re.sub(rf"\b{re.escape(wrong)}\b", lambda _m, r=right: r, out, flags=re.IGNORECASE)
    return out


def expand_snippet(text: str, snippets: dict[str, str] | None) -> str | None:
    if not snippets:
        return None
    low = text.strip().lower().strip(".!?")
    if low.startswith(("insert ", "type ")):
        low = low.split(" ", 1)[1].strip()
    return snippets.get(low)


def apply_spoken_repairs(text: str) -> str:
    """Apply bounded self-repairs like 'Tuesday, scratch that, Wednesday' left-to-right."""
    cur = text
    while True:
        m = _REPAIR_MARKERS.search(cur)
        if m is None:
            return cur
        prefix = cur[: m.start()].strip()
        rest = cur[m.end() :].lstrip(" ,.;:")
        if "." in prefix:
            before_sentence = prefix.rsplit(".", 1)[0].strip()
            cur = f"{before_sentence}. {rest}".strip() if before_sentence else rest
        else:
            cur = rest
    return cur or text


def clean_dictation(
    raw_text: str,
    dictionary: dict[str, str] | None = None,
    style: str = "neutral",
) -> str:
    """Deterministic cleanup: spoken repairs, fillers, punctuation, dictionary, and style."""
    text = raw_text.strip()
    if not text:
        return ""
    text = apply_spoken_repairs(text)
    text = _FILLERS.sub("", text)
    for pattern, repl in _SPOKEN_PUNCTUATION:
        text = pattern.sub(repl, text)
    text = re.sub(r"\s+([,.!?])", r"\1", text)
    text = re.sub(r"[ \t]{2,}", " ", text).strip()
    text = apply_dictionary(text, dictionary)
    if style == "code":
        for spoken_sym, real_sym in (
            (r"\bopen\s+paren\b", "("),
            (r"\bclose\s+paren\b", ")"),
            (r"\bequals\b", "="),
            (r"\bcolon\b", ":"),
        ):
            text = re.sub(spoken_sym, real_sym, text, flags=re.IGNORECASE)
        ident_pat = r"([a-zA-Z0-9]+(?:[ \t]+[a-zA-Z0-9]+){0,5})"
        text = re.sub(
            rf"\bsnake\s+case\s+{ident_pat}",
            lambda m: "_".join(m.group(1).lower().split()),
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(
            rf"\bcamel\s+case\s+{ident_pat}",
            lambda m: "".join(
                w.lower() if i == 0 else w.capitalize()
                for i, w in enumerate(m.group(1).split())
            ),
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(r"\s*\(\s*", "(", text)
        text = re.sub(r"\s*\)", ")", text)
    if style == "casual" and text.endswith(".") and text.count(".") == 1:
        text = text[:-1]
    if text and text[0].islower() and style != "code":
        text = text[0].upper() + text[1:]
    return text


def format_dictation(
    raw_text: str,
    mode: str,
    llm: LocalLLM | None = None,
    dictionary: dict[str, str] | None = None,
    snippets: dict[str, str] | None = None,
    window_title: str = "",
    language: str = "auto",
    app_styles: dict[str, str] | None = None,
) -> str:
    """Format dictated speech according to exact / clean / polished mode + snippets."""
    snippet_hit = expand_snippet(raw_text, snippets)
    if snippet_hit is not None:
        return snippet_hit

    if mode == "exact":
        return apply_dictionary(raw_text.strip(), dictionary)

    style = detect_app_style(window_title, custom_styles=app_styles)
    cleaned = clean_dictation(raw_text, dictionary=dictionary, style=style)
    if mode != "polished" or llm is None or not cleaned:
        return cleaned

    polished = llm.chat(
        system_prompt=(
            f"You are a precise multilingual dictation editor (app style: {style}, language hint: {language}). "
            "Fix grammar, capitalization, and punctuation in the dictated language itself without translating unless asked, "
            "without adding new ideas or changing numbers, names, URLs, or code. Return only the edited text."
        ),
        user_prompt=cleaned,
    )
    if not polished or len(polished) > len(cleaned) * 2.2 + 40:
        return cleaned
    return apply_dictionary(polished.strip(), dictionary)
