"""Plotly defaults shared by every chart in the app."""
from __future__ import annotations

import plotly.graph_objects as go

import settings

FONT = "DM Sans, Arial, sans-serif"


def tidy(fig: go.Figure, height: int = 340, legend: bool = True, title: str | None = None) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=44 if title else 14, b=60 if legend else 8),
        title=dict(text=title, x=0, xanchor="left", font=dict(family="Fraunces, Georgia, serif", size=16)) if title else None,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#FFFFFF",
        font=dict(family=FONT, color=settings.COLORS["espresso"], size=13),
        colorway=settings.CHART_SEQUENCE, showlegend=legend,
        legend=dict(orientation="h", yanchor="top", y=-0.2, x=0, xanchor="left", title=None),
        hoverlabel=dict(font_family=FONT),
    )
    fig.update_xaxes(showgrid=False, linecolor="#D9C3A8", ticks="outside", tickcolor="#D9C3A8")
    fig.update_yaxes(gridcolor="#F1E6D6", zeroline=False)
    return fig
