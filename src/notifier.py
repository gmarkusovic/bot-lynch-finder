"""Send the daily Telegram summary: one screen with signal changes, current buys and the watchlist."""

import html
import os

import requests

from criteria import LynchResult
from signal_state import state_key
from utils import fmt, pages_url, SIGNAL_EMOJI, SIGNAL_ORDER, SHOW_SIGNALS
import ai_analyst

_BUY_SIGNALS = {"COMPRA_FUERTE", "COMPRA"}
_MAX_CHANGES = 12
_MAX_BUYS = 5
_MAX_WATCHLIST = 15
_MAX_NEWS = 3
_MAX_AI_CHARS = 420
_MAX_CHARS = 4096


def _e(text) -> str:
    return html.escape(str(text)) if text is not None else ""


def _label(signal: str) -> str:
    return signal.replace("_", " ")


def _metrics(r: LynchResult) -> str:
    parts = []
    if r.peg:
        parts.append(f"PEG {fmt(r.peg, 2)}")
    if r.rsi is not None:
        parts.append(f"RSI {fmt(r.rsi, 0)}")
    if r.is_financial:
        parts.append("🏦")
    return " · ".join(parts)


def _line(r: LynchResult, suffix: str = "") -> str:
    emoji = SIGNAL_EMOJI.get(r.signal, "")
    metrics = _metrics(r)
    text = f"{emoji} <b>{_e(r.ticker)}</b> · {_label(r.signal)}"
    if suffix:
        text += f" {suffix}"
    if metrics:
        text += f" · {metrics}"
    return text


def _clip(text: str, limit: int = _MAX_AI_CHARS) -> str:
    """Shorten at a sentence end when possible, so the risk sentence isn't cut mid-word."""
    if len(text) <= limit:
        return text
    head = text[:limit]
    end = head.rfind(". ")
    if end > limit // 2:
        return head[: end + 1]
    return head[: head.rfind(" ")].rstrip(",;:") + "…"


def find_changes(
    all_results: dict[str, list[LynchResult]], previous: dict[str, str]
) -> list[tuple[LynchResult, str | None]]:
    """
    Return (result, previous_signal) for tickers whose signal moved into or out of an
    actionable state. previous_signal is None when the ticker is new to the screen.
    """
    changes: list[tuple[LynchResult, str | None]] = []
    for market, results in all_results.items():
        for r in results:
            before = previous.get(state_key(market, r.ticker))
            if before == r.signal:
                continue
            if r.signal in SHOW_SIGNALS or before in SHOW_SIGNALS:
                changes.append((r, before))
    rank = {s: i for i, s in enumerate(SIGNAL_ORDER)}
    changes.sort(key=lambda c: (rank.get(c[0].signal, 99), c[0].peg or 99))
    return changes


def _top_buys(all_results: dict[str, list[LynchResult]]) -> list[LynchResult]:
    seen: set[str] = set()
    buys: list[LynchResult] = []
    for market, results in all_results.items():
        if market == "watchlist":
            continue
        for r in results:
            if r.signal in _BUY_SIGNALS and r.ticker not in seen:
                seen.add(r.ticker)
                buys.append(r)
    buys.sort(key=lambda r: (0 if r.signal == "COMPRA_FUERTE" else 1, r.peg or 99))
    return buys


def _market_line(market: str, results: list[LynchResult]) -> str:
    passed = sum(1 for r in results if r.passes_all)
    buys = sum(1 for r in results if r.signal in _BUY_SIGNALS)
    return f"{_e(market.upper())}: {len(results)} analizadas · {passed} pasan Lynch · {buys} en compra"


def _headlines(tickers: list[tuple[str, str]]) -> dict[str, str]:
    if not tickers:
        return {}
    from research_enricher import enrich_signals

    news = enrich_signals(tickers)
    return {t: text.split("\n", 1)[0].lstrip("• ").strip() for t, text in news.items() if text}


def format_summary(
    all_results: dict[str, list[LynchResult]],
    date_str: str,
    previous: dict[str, str] | None,
    ai_comments: dict[str, str] | None = None,
    headlines: dict[str, str] | None = None,
) -> str:
    ai_comments = ai_comments or {}
    headlines = headlines or {}
    lines = [f"📊 <b>LynchFinder — {_e(date_str)}</b>"]

    for market, results in all_results.items():
        if market != "watchlist":
            lines.append(_market_line(market, results))

    lines.append("\n<b>Cambios desde el último reporte</b>")
    if previous is None:
        lines.append("Primer reporte con seguimiento: desde mañana verás solo lo que cambia.")
    else:
        changes = find_changes(all_results, previous)
        if not changes:
            lines.append("Sin cambios de señal.")
        for r, before in changes[:_MAX_CHANGES]:
            suffix = f"(antes {_label(before)})" if before else "(nueva)"
            lines.append(_line(r, suffix))
            if r.ticker in headlines:
                lines.append(f"   📰 {_e(headlines[r.ticker])}")
        if len(changes) > _MAX_CHANGES:
            lines.append(f"… y {len(changes) - _MAX_CHANGES} más en el reporte web")

    buys = _top_buys(all_results)
    if buys:
        lines.append(f"\n<b>Compras vigentes</b> ({len(buys)})")
        for r in buys[:_MAX_BUYS]:
            lines.append(_line(r))
            comment = ai_comments.get(r.ticker)
            if comment:
                lines.append(f"   🤖 {_e(_clip(comment))}")

    watchlist = all_results.get("watchlist", [])
    if watchlist:
        lines.append("\n<b>Watchlist</b>")
        for r in watchlist[:_MAX_WATCHLIST]:
            lynch = "Lynch OK" if r.passes_all else "Lynch NO"
            lines.append(f"{_line(r)} · {lynch}")

    url = pages_url()
    footer = "\n/check TICKER para el detalle de una acción"
    if url:
        footer = f'\n🔗 <a href="{_e(url)}">Reporte completo</a> · /check TICKER para el detalle'
    lines.append(footer)
    return "\n".join(lines)


def _split_message(text: str) -> list[str]:
    """Split into ≤4096-char chunks, breaking only on newlines."""
    if len(text) <= _MAX_CHARS:
        return [text]
    chunks: list[str] = []
    current = ""
    for line in text.split("\n"):
        candidate = current + line + "\n"
        if len(candidate) > _MAX_CHARS:
            if current:
                chunks.append(current.rstrip("\n"))
            current = line + "\n"
        else:
            current = candidate
    if current.strip():
        chunks.append(current.rstrip("\n"))
    return chunks


def _post(token: str, chat_id: str, text: str) -> bool:
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=10,
        )
        if not resp.ok:
            print(f"[notifier] Telegram error: {resp.status_code} — {resp.text[:300]}")
        return resp.ok
    except Exception as e:
        print(f"[notifier] Excepción al enviar: {e}")
        return False


def build_message(
    all_results: dict[str, list[LynchResult]], date_str: str, previous: dict[str, str] | None
) -> str:
    buys = _top_buys(all_results)
    ai_comments = ai_analyst.analyze(buys)

    new_buys: list[tuple[str, str]] = []
    if previous is not None:
        for r, _ in find_changes(all_results, previous):
            if r.signal in _BUY_SIGNALS and len(new_buys) < _MAX_NEWS:
                new_buys.append((r.ticker, r.name))
    return format_summary(all_results, date_str, previous, ai_comments, _headlines(new_buys))


def send_telegram(
    all_results: dict[str, list[LynchResult]],
    date_str: str,
    previous: dict[str, str] | None = None,
    dry_run: bool = False,
) -> None:
    """Send one summary message (split only if it ever exceeds Telegram's 4096-char limit)."""
    message = build_message(all_results, date_str, previous)
    chunks = _split_message(message)

    if dry_run:
        print(f"[notifier] Dry run: {len(chunks)} mensaje(s), {len(message)} chars.\n")
        print(message)
        return

    token   = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("[notifier] TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID no configurados — omitiendo.")
        return

    print(f"[notifier] Enviando {len(chunks)} mensaje(s), total {len(message)} chars.")
    for i, chunk in enumerate(chunks, 1):
        ok = _post(token, chat_id, chunk)
        print(f"[notifier] Mensaje {i}/{len(chunks)} {'enviado' if ok else 'ERROR'}.")
