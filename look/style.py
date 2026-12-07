"""Visual language of the app: warm 'kitchen ticket' cards on a cream background."""
from __future__ import annotations

import html

import streamlit as st

import settings

C = settings.COLORS

CSS = f"""
<style>
.block-container, [data-testid="stMainBlockContainer"] {{ padding-top: 3.8rem; max-width: 1280px; }}
h1, h2, h3 {{ letter-spacing: -0.01em; }}
.fw-eyebrow {{ text-transform: uppercase; letter-spacing: .16em; font-size: .72rem; font-weight: 700;
               color: {C['paprika']}; margin-bottom: .1rem; }}
.fw-lede {{ color: {C['muted']}; font-size: 1.02rem; margin-top: -.4rem; margin-bottom: 1.1rem; }}
.fw-kpi {{ background: #fff; border: 1px solid #EBDCC8; border-radius: 6px; padding: .85rem 1rem .8rem;
           border-top: 4px solid {C['paprika']}; height: 100%; }}
.fw-kpi.alt {{ border-top-color: {C['slate']}; }}
.fw-kpi.gold {{ border-top-color: {C['saffron']}; }}
.fw-kpi.plum {{ border-top-color: {C['plum']}; }}
.fw-kpi .lab {{ font-size: .78rem; color: {C['muted']}; text-transform: uppercase; letter-spacing: .08em; font-weight: 600; }}
.fw-kpi .val {{ font-family: Fraunces, Georgia, serif; font-size: 1.85rem; font-weight: 700; color: {C['espresso']};
                line-height: 1.15; margin-top: .15rem; }}
.fw-kpi .sub {{ font-size: .82rem; color: {C['muted']}; margin-top: .1rem; }}
.fw-kpi .sub b.up {{ color: {C['good']}; }} .fw-kpi .sub b.down {{ color: {C['bad']}; }}
.fw-ticket {{ background: #fff; border: 1.5px dashed #D9C3A8; border-radius: 4px; padding: .8rem .95rem .7rem;
              position: relative; margin-bottom: .8rem; }}
.fw-ticket:before {{ content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 5px;
                     background: var(--slot); border-radius: 4px 0 0 4px; }}
.fw-ticket .top {{ display: flex; justify-content: space-between; align-items: baseline; gap: .5rem; }}
.fw-ticket .name {{ font-weight: 700; font-size: 1.02rem; color: {C['espresso']}; }}
.fw-ticket .qty {{ font-family: Fraunces, Georgia, serif; font-size: 2.1rem; font-weight: 700; color: {C['paprika']};
                   line-height: 1; }}
.fw-ticket .qty small {{ font-family: 'DM Sans', sans-serif; font-size: .75rem; color: {C['muted']}; font-weight: 500; }}
.fw-ticket .meta {{ font-size: .82rem; color: {C['muted']}; margin-top: .35rem; line-height: 1.45; }}
.fw-ticket .meta b {{ color: {C['espresso']}; }}
.fw-pill {{ display: inline-block; padding: .08rem .55rem; border-radius: 999px; font-size: .72rem; font-weight: 700;
            letter-spacing: .03em; }}
.fw-pill.High {{ background: #E3F1E9; color: {C['good']}; }}
.fw-pill.Medium {{ background: #FBF0D9; color: #8A5E05; }}
.fw-pill.Low {{ background: #F9E1DE; color: {C['bad']}; }}
.fw-band {{ background: {C['oat']}; border-radius: 6px; padding: .7rem 1rem; margin: .2rem 0 1rem;
            display: flex; flex-wrap: wrap; gap: 1.4rem; font-size: .92rem; }}
.fw-band span b {{ color: {C['paprika']}; }}
.fw-finding {{ border-left: 4px solid; padding: .45rem .8rem; margin: .3rem 0; border-radius: 0 4px 4px 0;
               font-size: .9rem; background: #fff; }}
.fw-finding.confirm {{ border-color: {C['bad']}; }}
.fw-finding.warn {{ border-color: {C['warn']}; }}
.fw-finding.info {{ border-color: {C['slate']}; }}
.fw-step {{ display: grid; grid-template-columns: 92px 1fr; gap: .8rem; padding: .55rem 0;
            border-bottom: 1px dotted #DCC9B1; }}
.fw-step .tag {{ font-family: 'JetBrains Mono', monospace; font-size: .74rem; font-weight: 700; color: #fff;
                 background: {C['espresso']}; border-radius: 3px; padding: .2rem .4rem; height: fit-content;
                 text-align: center; }}
.fw-step ul {{ margin: .25rem 0 0 1rem; padding: 0; font-size: .84rem; color: {C['muted']}; }}
.fw-tip {{ background: #fff; border: 1px solid #EBDCC8; border-radius: 6px; padding: .7rem .9rem; margin-bottom: .6rem; }}
.fw-tip .why {{ color: {C['muted']}; font-size: .83rem; margin-top: .2rem; }}
.fw-empty {{ text-align: center; padding: 2.4rem 1rem; border: 2px dashed #E0CDB5; border-radius: 8px;
             color: {C['muted']}; background: #fffdf9; }}
section[data-testid="stSidebar"] .fw-side {{ font-size: .8rem; color: #CDB9A3; line-height: 1.5; }}
</style>
"""


def inject() -> None:
    st.html(CSS)


def heading(eyebrow: str, title: str, lede: str = "") -> None:
    st.html(f'<div class="fw-eyebrow">{html.escape(eyebrow)}</div>')
    st.title(title)
    if lede:
        st.html(f'<div class="fw-lede">{html.escape(lede)}</div>')


def kpi(label: str, value: str, sub: str = "", tone: str = "") -> str:
    return (f'<div class="fw-kpi {tone}"><div class="lab">{html.escape(label)}</div>'
            f'<div class="val">{html.escape(value)}</div><div class="sub">{sub}</div></div>')


def kpi_row(cards: list[str]) -> None:
    cols = st.columns(len(cards))
    for col, card in zip(cols, cards):
        col.html(card)


def pill(level: str) -> str:
    return f'<span class="fw-pill {html.escape(level)}">{html.escape(level)} confidence</span>'


def ticket(p) -> str:
    color = settings.SLOT_COLORS[p.slot]
    batch = (f"First batch <b>{p.first_batch}</b>, keep <b>{p.top_up}</b> ready to top up<br>"
             if p.top_up else "Cook in one go<br>")
    diff = p.recommended - p.old_rule_qty
    return (f'<div class="fw-ticket" style="--slot:{color}"><div class="top"><div><div class="name">'
            f'{html.escape(p.item)}</div>{pill(p.confidence)}</div>'
            f'<div class="qty">{p.recommended}<small> plates</small></div></div>'
            f'<div class="meta">Forecast <b>{p.forecast:.0f}</b> &middot; likely {p.low:.0f} to {p.high:.0f}<br>'
            f'{batch}Old rule {p.old_rule_qty} ({diff:+d}) &middot; expected leftover ~{p.expected_left:.0f}</div></div>')


def finding(f) -> str:
    label = {"confirm": "Please confirm", "warn": "Check", "info": "Note"}[f.level]
    return f'<div class="fw-finding {f.level}"><b>{label}:</b> {html.escape(f.text)}</div>'


def trace(steps) -> str:
    rows = []
    for s in steps:
        details = "".join(f"<li>{html.escape(d)}</li>" for d in s.details)
        rows.append(f'<div class="fw-step"><div class="tag">{html.escape(s.name)}</div><div>{html.escape(s.summary)}'
                    f'{"<ul>" + details + "</ul>" if details else ""}</div></div>')
    return "".join(rows)


def tip(t) -> str:
    return f'<div class="fw-tip">{html.escape(t.text)}<div class="why">{html.escape(t.why)}</div></div>'


def empty(text: str) -> None:
    st.html(f'<div class="fw-empty">{html.escape(text)}</div>')


def rupees(x: float) -> str:
    """Indian digit grouping: 1234567 -> 12,34,567."""
    n = int(round(abs(x)))
    s = str(n)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-" if x < 0 else "") + "Rs " + s
