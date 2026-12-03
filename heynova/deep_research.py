"""Autonomous multi-step Deep Research engine with mid-run steering and cited reports."""

from __future__ import annotations

import datetime as dt
import html
import re
import threading
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import httpx

from heynova.config import get_data_dir

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}


def _strip_html(raw: str, max_chars: int = 2400) -> str:
    txt = re.sub(r"(?is)<(script|style|noscript|svg).*?>.*?</\1>", " ", raw)
    txt = re.sub(r"(?s)<[^>]+>", " ", txt)
    txt = html.unescape(txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:max_chars]


def _ddg_search(query: str, max_results: int = 6) -> list[dict[str, str]]:
    """Lightweight HTML DuckDuckGo Lite search returning [{title, url, snippet}]."""
    q = urllib.parse.quote_plus(query.strip())
    url = f"https://lite.duckduckgo.com/lite/?q={q}"
    results: list[dict[str, str]] = []
    try:
        r = httpx.get(url, headers=_HEADERS, timeout=12.0, follow_redirects=True)
        if r.status_code != 200:
            return results
        links = re.findall(
            r'<a[^>]+class=["\']result-link["\'][^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
            r.text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        snippets = re.findall(
            r'<td[^>]+class=["\']result-snippet["\'][^>]*>(.*?)</td>',
            r.text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        for idx, (href, raw_title) in enumerate(links[:max_results]):
            clean_url = html.unescape(href).strip()
            if "uddg=" in clean_url:
                parsed = urllib.parse.parse_qs(urllib.parse.urlparse(clean_url).query)
                clean_url = parsed.get("uddg", [clean_url])[0]
            title = _strip_html(raw_title, 140) or clean_url
            snip = _strip_html(snippets[idx], 320) if idx < len(snippets) else ""
            if clean_url.startswith("http"):
                results.append({"title": title, "url": clean_url, "snippet": snip})
    except Exception:
        pass
    return results


def _fetch_page_excerpt(url: str, timeout_s: float = 9.0) -> str:
    try:
        r = httpx.get(url, headers=_HEADERS, timeout=timeout_s, follow_redirects=True)
        if r.status_code != 200 or "text" not in r.headers.get("content-type", "text/html").lower():
            return ""
        return _strip_html(r.text, max_chars=2600)
    except Exception:
        return ""


@dataclass
class ResearchSessionControl:
    """Thread-safe steering and cancellation handle for live Deep Research runs."""

    abort_event: threading.Event = field(default_factory=threading.Event)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _steering_notes: list[str] = field(default_factory=list)

    def steer(self, note: str) -> None:
        clean = (note or "").strip()
        if clean:
            with self._lock:
                self._steering_notes.append(clean)

    def pop_steering_notes(self) -> list[str]:
        with self._lock:
            out = list(self._steering_notes)
            self._steering_notes.clear()
            return out


def _plan_subqueries(llm, topic: str, depth: str = "standard") -> list[str]:
    n_queries = 5 if depth == "deep" else 3
    if llm is not None:
        raw = llm.chat(
            "You are a research planner. Break the topic into focused web search queries. "
            f"Output ONLY {n_queries} plain search queries, one per line, no numbering.",
            f"Topic: {topic}",
            max_tokens=180,
        )
        if raw:
            lines = [re.sub(r"^[\d\-\*\.\)\s]+", "", ln).strip() for ln in raw.splitlines() if ln.strip()]
            if lines:
                return lines[:n_queries]
    return [
        f"{topic} overview facts 2025 2026",
        f"{topic} comparison analysis pros cons",
        f"{topic} latest benchmarks metrics specifications",
        f"{topic} real world examples case studies",
        f"{topic} limitations risks future roadmap",
    ][:n_queries]


def run_deep_research(
    llm,
    topic: str,
    depth: str = "standard",
    store=None,
    on_progress: Callable[[str], None] | None = None,
    control: ResearchSessionControl | None = None,
) -> dict[str, object]:
    """Run autonomous multi-step web research with parallel page synthesis and cited Markdown output."""
    clean_topic = (topic or "").strip()
    if not clean_topic:
        return {"ok": False, "error": "Research topic is empty."}

    ctrl = control or ResearchSessionControl()
    def _emit(msg: str) -> None:
        if on_progress is not None:
            on_progress(msg)

    _emit(f"Planning sub-queries for: {clean_topic}...")
    subqueries = _plan_subqueries(llm, clean_topic, depth=depth)

    seen_urls: set[str] = set()
    sources: list[dict[str, str]] = []
    evidence_blocks: list[str] = []

    def _gather_queries(queries: list[str]) -> None:
        nonlocal sources
        candidates: list[dict[str, str]] = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {pool.submit(_ddg_search, q, 5): q for q in queries}
            for fut in as_completed(futs):
                if ctrl.abort_event.is_set():
                    return
                for item in fut.result():
                    u = item["url"]
                    if u not in seen_urls:
                        seen_urls.add(u)
                        candidates.append(item)

        max_fetch = 10 if depth == "deep" else 6
        targets = candidates[:max_fetch]
        _emit(f"Reading {len(targets)} web sources in parallel...")
        with ThreadPoolExecutor(max_workers=4) as pool:
            page_futs = {pool.submit(_fetch_page_excerpt, it["url"]): it for it in targets}
            for fut in as_completed(page_futs):
                if ctrl.abort_event.is_set():
                    return
                item = page_futs[fut]
                excerpt = fut.result() or item.get("snippet", "")
                idx = len(sources) + 1
                sources.append({"id": str(idx), "title": item["title"], "url": item["url"]})
                evidence_blocks.append(f"[{idx}] {item['title']} ({item['url']})\n{excerpt[:1800]}")

    _gather_queries(subqueries)
    if ctrl.abort_event.is_set():
        return {"ok": False, "error": "Deep research cancelled."}

    # Mid-run user steering pass
    steer_notes = ctrl.pop_steering_notes()
    if steer_notes:
        _emit(f"Applying user steering: {'; '.join(steer_notes)}")
        _gather_queries([f"{clean_topic} {sn}" for sn in steer_notes[:2]])

    _emit(f"Synthesizing cited report from {len(sources)} sources...")
    joined_evidence = "\n\n---\n\n".join(evidence_blocks[:14])
    steering_ctx = f"\nUser mid-run steering priorities: {'; '.join(steer_notes)}" if steer_notes else ""

    report_md = ""
    if llm is not None:
        prompt = (
            f"Research Topic: {clean_topic}{steering_ctx}\n\n"
            f"Collected Sources & Evidence:\n{joined_evidence or 'No external snippets fetched; state limitations clearly.'}\n\n"
            "Write a comprehensive, structured Markdown research report with:\n"
            "1. Executive Summary\n"
            "2. Key Findings & Analysis (use inline citations like [1], [2])\n"
            "3. Comparison / Trade-offs Table (where relevant)\n"
            "4. Concrete Recommendations & Open Questions\n"
            "Keep claims grounded strictly in the collected sources."
        )
        report_md = llm.chat(
            "You are HeyNova Deep Research Analyst. Synthesize thorough, accurate, cited Markdown reports.",
            prompt,
            max_tokens=2200,
        ) or ""

    if not report_md:
        bullets = "\n".join(f"- **[{s['id']}] {s['title']}** — {s['url']}" for s in sources)
        report_md = (
            f"# Deep Research: {clean_topic}\n\n"
            f"_Generated {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}_\n\n"
            "## Collected Sources\n"
            f"{bullets or '- No live web sources retrieved (check network connectivity).'}\n\n"
            "## Extracted Notes\n"
            + ("\n\n".join(evidence_blocks[:5]) if evidence_blocks else "No excerpts retrieved.")
        )

    if sources and "## Sources" not in report_md:
        refs = "\n".join(f"[{s['id']}] [{s['title']}]({s['url']})" for s in sources)
        report_md = report_md.rstrip() + f"\n\n## Sources\n{refs}\n"

    research_dir = Path.home() / "Documents" / "HeyNova Research"
    try:
        research_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        research_dir = get_data_dir() / "research"
        research_dir.mkdir(parents=True, exist_ok=True)

    slug = re.sub(r"[^a-zA-Z0-9]+", "_", clean_topic.lower()).strip("_")[:42] or "report"
    ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = research_dir / f"{slug}_{ts}.md"
    out_path.write_text(report_md, encoding="utf-8")

    if store is not None:
        try:
            store.add_research_run(clean_topic, report_md, sources)
            store.log_audit("research", "deep_research", f"{clean_topic} ({len(sources)} sources)")
        except Exception:
            pass

    _emit("Deep Research complete.")
    return {
        "ok": True,
        "topic": clean_topic,
        "report_md": report_md,
        "sources": sources,
        "file_path": str(out_path),
    }
