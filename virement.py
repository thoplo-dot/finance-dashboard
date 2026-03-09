"""Module for analysing virement (budget transfer) data.

The source files are Excel exports from the Ministry's system.  This module
provides utilities to load the data, filter by fiscal year and produce
summaries or simple plots.  It is deliberately independent of Streamlit so it
can be reused in other contexts (scripts, tests, etc.).

Example usage::

    import virement
    df = virement.load_virement("lmbs_rokka208182.xlsx")
    fy81 = virement.filter_by_fiscal_year(df, "2081/82")
    print(virement.summarize_by_ministry(fy81))

The helper :func:`human_format` is re-exported from :mod:`app` to keep
currency formatting consistent across modules.
"""

from __future__ import annotations

import pandas as pd
from pathlib import Path
from typing import Dict, Tuple, Optional

# some functions in this module rely on ``human_format`` defined in app.py
# to avoid a circular import we import lazily within functions when needed.


def load_virement(path: Path | str) -> pd.DataFrame:
    """Read an Excel virement file and return the main data frame.

    If the workbook contains a sheet called ``Cleaned Data`` that sheet is
    used.  Otherwise the first sheet is returned.  Date/time columns are
    converted to ``datetime`` when present.
    """
    path = Path(path)
    xls = pd.ExcelFile(path)
    # prefer cleaned sheet if available
    sheet = "Cleaned Data" if "Cleaned Data" in xls.sheet_names else xls.sheet_names[0]
    df = xls.parse(sheet)
    if "DATETIME" in df.columns:
        df["DATETIME"] = pd.to_datetime(df["DATETIME"], errors="coerce")
    return df


def filter_by_fiscal_year(df: pd.DataFrame, fiscal_year: str) -> pd.DataFrame:
    """Return only the rows matching a given fiscal year string.

    Fiscal year strings are expected in the format used in the sheet, e.g.
    ``"2081/82"``.
    """
    return df.loc[df.get("BUD_YEAR") == fiscal_year].copy()


def summarize_by_ministry(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate total deducted/added amounts by source ministry."""
    if df.empty:
        return pd.DataFrame()

    summary = (
        df.groupby("FROM_MINISTRY_NDESC")[["DEDUCTED_AMOUNT", "ADDED_AMOUNT"]]
        .sum()
        .rename(columns={
            "DEDUCTED_AMOUNT": "Total Deducted",
            "ADDED_AMOUNT": "Total Added",
        })
    )
    return summary


def pivot_by_province(df: pd.DataFrame) -> pd.DataFrame:
    """Return a pivot table of added/deducted amounts indexed by province."""
    if df.empty:
        return pd.DataFrame()
    pivot = pd.pivot_table(
        df,
        index="PROVNC_CODE",
        values=["DEDUCTED_AMOUNT", "ADDED_AMOUNT"],
        aggfunc="sum",
        fill_value=0,
    )
    return pivot


def summary_metrics(df: pd.DataFrame) -> Dict[str, float]:
    """Compute a small set of high-level metrics from a virement data frame."""
    return {
        "total_deducted": float(df["DEDUCTED_AMOUNT"].sum()),
        "total_added": float(df["ADDED_AMOUNT"].sum()),
        "count_records": int(len(df)),
    }


def human_format(val: float) -> str:  # pragma: no cover (re-exported)
    # ``app.human_format`` is the authoritative version; import lazily to avoid
    # circularity.
    from app import human_format as _hf

    return _hf(val)


def plot_added_vs_deducted(df: pd.DataFrame):
    """Return a simple Plotly figure comparing added and deducted totals.

    This is just an overall bar chart; for more detailed breakdowns use
    :func:`plot_by_sub_project`.
    """
    import plotly.graph_objects as go

    metrics = summary_metrics(df)
    fig = go.Figure(
        go.Bar(
            x=["Deducted", "Added"],
            y=[metrics["total_deducted"], metrics["total_added"]],
            marker_color=["#ff6b6b", "#00c78c"],
        )
    )
    fig.update_layout(template="plotly_dark", yaxis_title="Amount (रू Cr)")
    return fig


def plot_by_sub_project(df: pd.DataFrame, top_n: int = 10):
    """Produce a bar chart of net movement by FROM_SUB_PROJECT_CODE.

    The net movement is calculated as (Added - Deducted) per sub‑project.
    Only the largest ``top_n`` projects by absolute movement are plotted.

    Returns a Plotly figure that can be rendered directly in Streamlit.
    """
    import plotly.graph_objects as go

    if df.empty:
        return None

    # compute totals
    agg = (
        df.groupby("FROM_SUB_PROJECT_CODE")[["ADDED_AMOUNT", "DEDUCTED_AMOUNT"]]
        .sum()
    )
    agg["net"] = agg["ADDED_AMOUNT"] - agg["DEDUCTED_AMOUNT"]
    agg["abs_net"] = agg["net"].abs()
    agg = agg.sort_values("abs_net", ascending=False).head(top_n)

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=agg.index.astype(str), y=agg["net"], marker_color="#4facfe"
    ))
    fig.update_layout(
        template="plotly_dark",
        xaxis_title="Sub‑project code",
        yaxis_title="Net movement (Added − Deducted)",
        margin=dict(t=10, b=0),
    )
    return fig
