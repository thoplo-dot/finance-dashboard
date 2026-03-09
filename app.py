import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime
import io
import virement
import pdf_utils


def human_format(val: float) -> str:
    """Convert a value expressed in *crore* into an appropriately scaled string.

    The hierarchy follows Nepalese units:
    - `<1` crore → show in **lakhs**
    - `[1,100)` crore → **crore**
    - `[100,10000)` crore → **arba** (100 crore)
    - `>=10000` crore → **kharba** (10 000 crore)
    """
    # ``val`` is assumed to be in crore.
    if val >= 1e4:
        return f"रू{val/1e4:.2f} Kharba"
    elif val >= 100:
        return f"रू{val/100:.2f} Arba"
    elif val >= 1:
        return f"रू{val:.2f} Cr"
    else:
        return f"रू{val*100:.2f} Lakh"


def scale_for_plot(*arrays):
    """Given one or more numeric series in crore, pick a common scale/UI.

    Returns ``(factor, unit)`` such that dividing the original values by
    ``factor`` yields numbers suitable for plotting, and ``unit`` is the
    string to display on the axis (e.g. "Cr", "Arba").
    """
    maxv = 0
    for arr in arrays:
        try:
            m = np.nanmax(np.abs(arr.values if hasattr(arr, "values") else arr))
        except Exception:
            m = np.nanmax(np.abs(arr))
        if m > maxv:
            maxv = m
    if maxv >= 1e4:
        return 1e4, "Kharba"
    elif maxv >= 100:
        return 100, "Arba"
    elif maxv >= 1:
        return 1, "Cr"
    else:
        return 0.01, "Lakh"

# ─── Page Config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Ministry of Finance, Nepal - Fiscal Dashboard",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Styling ───────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main { background-color: #0e1117; }
    .section-header {
        font-size: 1.2rem; font-weight: 700;
        color: #c8d3e8; border-bottom: 2px solid #2d3448;
        padding-bottom: 8px; margin-bottom: 16px;
    }
    [data-testid="stSidebar"] { background-color: #111827; }
    .stSelectbox label, .stSlider label { color: #8b9ab3 !important; }
    .upload-box {
        border: 2px dashed #2d3448; border-radius: 12px;
        padding: 32px; text-align: center; color: #6b7a99;
        background: #13192a; margin: 16px 0;
    }
    .upload-box h3 { color: #8b9ab3; margin-bottom: 8px; }
    .stat-chip {
        display: inline-block; background: #1a2235;
        border: 1px solid #2d3448; border-radius: 20px;
        padding: 4px 14px; font-size: 0.82rem; color: #8b9ab3;
        margin: 3px;
    }
</style>
""", unsafe_allow_html=True)

# ─── Data Generation ───────────────────────────────────────────────────────────
@st.cache_data
def generate_data(fiscal_year: int):
    rng = np.random.default_rng(fiscal_year)
    months = pd.date_range(start=f"{fiscal_year}-04-01", periods=12, freq="MS")

    revenue_sources = {
        "Income Tax":       rng.integers(800, 1200, 12),
        "GST":              rng.integers(2500, 3500, 12),
        "Corporate Tax":    rng.integers(400, 600, 12),
        "Customs Duty":     rng.integers(600, 900, 12),
        "Excise Duty":      rng.integers(300, 500, 12),
        "Non-Tax Revenue":  rng.integers(200, 400, 12),
        "Capital Receipts": rng.integers(100, 200, 12),
    }
    revenue_df = pd.DataFrame(revenue_sources, index=months)

    expenditure_sources = {
        "Defence":          rng.integers(1500, 2000, 12),
        "Agriculture":      rng.integers(800, 1200, 12),
        "Health":           rng.integers(400, 600, 12),
        "Education":        rng.integers(600, 900, 12),
        "Infrastructure":   rng.integers(2000, 3000, 12),
        "Social Welfare":   rng.integers(500, 800, 12),
        "Debt Servicing":   rng.integers(1200, 1600, 12),
        "Administration":   rng.integers(300, 500, 12),
    }
    expenditure_df = pd.DataFrame(expenditure_sources, index=months)

    budget = {
        "Income Tax": 380000, "GST": 1900000, "Corporate Tax": 260000,
        "Customs Duty": 195000, "Excise Duty": 130000,
        "Non-Tax Revenue": 105000, "Capital Receipts": 72000,
    }
    actuals = {k: int(revenue_df[k].sum() * rng.uniform(0.88, 1.05)) for k in budget}

    quarters = ["Q1", "Q2", "Q3", "Q4"]
    econ = pd.DataFrame({
        "Quarter": quarters,
        "GDP Growth (%)": rng.uniform(5.5, 8.5, 4).round(2),
        "Inflation (%)":  rng.uniform(3.2, 6.8, 4).round(2),
        "Fiscal Deficit (% GDP)": rng.uniform(4.8, 6.2, 4).round(2),
        "Revenue Deficit (% GDP)": rng.uniform(2.1, 3.8, 4).round(2),
    })

    debt = pd.DataFrame({
        "Category": ["Internal Debt", "External Debt", "Market Borrowings",
                      "Small Savings", "Provident Funds", "Others"],
        "Amount (रू Lakh Cr)": [85.4, 22.1, 68.3, 15.2, 12.8, 9.6],
    })

    return revenue_df, expenditure_df, budget, actuals, econ, debt


# ─── Anusuchi 1 Data ───────────────────────────────────────────────────────────
@st.cache_data
def generate_anusuchi1():
    """Return Anusuchi 1 (आय व्ययको विवरण) data in Lakh Rupees.

    Values are representative figures matching the structure of the
    Ministry of Finance FY 2082/83 budget statement.
    """
    # Amounts in Lakh Rupees — transcribed from MoF Nepal Anusuchi 1, FY 2082/83.
    # Columns: क्र, विवरण, समूह,
    #          २०८०/८१ यथार्थ, २०८१/८२ संशोधित, २०८२/८३ लक्ष्य,
    #          नेपाल सरकार, वैदेशिक अनुदान, वैदेशिक ऋण
    rows = [
        (1,  "राजस्व (२+३+४)",                          "revenue",    10529193, 12633563, 14500000, 14500000,       0,       0),
        (2,  "कर",                                       "revenue",     9224243, 11351922, 13324239, 13324239,       0,       0),
        (3,  "अन्य राजस्व",                             "revenue",     1131319,  1162238,  1053600,  1053600,       0,       0),
        (4,  "विविध प्राप्ति",                          "revenue",      173631,   119403,   122161,   122161,       0,       0),
        (5,  "राजस्व बाँडफाँटवफर्त",                   "revenue",     1365560,  1500000,  1800000,  1800000,       0,       0),
        (6,  "संघीय सञ्चित कोषमा दाखिल हुने (१–५)",   "revenue",     9163633, 11133563, 12700000, 12700000,       0,       0),
        (7,  "अनुदान",                                  "revenue",      438460,   849480,  4348690,        0, 4348690,       0),
        (8,  "सीमित सरकारको राजस्व र अनुदान (६+७)",   "revenue",     9602093, 11983043, 17048690, 12700000, 4348690,       0),
        (9,  "खर्च (१०+११+१२)",                         "expenditure", 11931920, 13520340, 19510000, 14926650, 4348690,  234660),
        (10, "चालु",                                     "expenditure",  7631920,  9180340, 11260000, 11260000,       0,       0),
        (11, "पुँजीगत",                                 "expenditure",  2631920,  2980340,  3800000,  2080340, 1485000,  234660),
        (12, "वित्तीय हस्तान्तरण",                     "expenditure",  1668080,  1360000,  4450000,  1586310, 2863690,       0),
        (13, "बजेट बचत(–)/न्यून(+) (९–८)",             "balance",     2329827,  1537297,  2461310,        0,       0,       0),
        (14, "वित्तीय व्यवस्था",                        "financing",   2329827,  1537297,  2461310,        0,       0,       0),
        (15, "आन्तरिक वित्तीय सम्पति (१६+१७)",         "financing",    460820,   552430,   650430,        0,       0,       0),
        (16, "सार्वजनिक संस्थानमा ऋण लगानी",           "financing",    310840,   331430,   419020,        0,       0,       0),
        (17, "संस्थानमा शेयर लगानी",                   "financing",    149980,   221000,   231410,        0,       0,       0),
        (18, "बाह्य वित्तीय सम्पति (१९)",              "financing",     21610,    32910,    40000,        0,       0,       0),
        (19, "वैदेशिक शेयर लगानी",                     "financing",     21610,    32910,    40000,        0,       0,       0),
        (20, "आन्तरिक वित्तीय दायित्व (२१+२२)",        "financing",   -291820,  -310000,  -991920,        0,       0,       0),
        (21, "अन्य सरकारको ऋण प्राप्ति",               "financing",   -238420,  -250000,  -900000,        0,       0,       0),
        (22, "राष्ट्रिय बचत बाण्ड सेवा शुल्क भुक्तानी","financing",   -53400,   -60000,   -91920,        0,       0,       0),
        (23, "बाह्य वित्तीय दायित्व (२४+२५)",          "financing",   -603360,  -915000, -2101940,        0,       0,       0),
        (24, "वैदेशिक ऋणको प्राप्ति",                  "financing",   -195150,  -215000,  -234660,        0,       0, -234660),
        (25, "वैदेशिक ऋण साँवा भुक्तानी",              "financing",    408210,   700000,  1867280,        0,       0,       0),
        (26, "बजेट बचत(–)/न्यून(+) (१३+१४)",           "balance",           0,        0,        0,        0,       0,       0),
        (27, "कुल आम्दानी (८+२१+२४)",                  "total",       13213192, 15661304, 19283350, 12700000, 4348690,  234660),
        (28, "कुल खर्च (९+१५+१८+२३+२५)",               "total",       13213192, 15661304, 19283350, 14926650, 4348690,  234660),
    ]
    cols = ["क्र", "विवरण", "समूह",
            "२०८०/८१ यथार्थ", "२०८१/८२ संशोधित", "२०८२/८३ लक्ष्य",
            "नेपाल सरकार", "वैदेशिक अनुदान", "वैदेशिक ऋण"]
    return pd.DataFrame(rows, columns=cols)


# ─── Excel Parsing ─────────────────────────────────────────────────────────────
@st.cache_data
def parse_excel(file_bytes: bytes, filename: str):
    """Return dict of {sheet_name: DataFrame}."""
    xls = pd.ExcelFile(io.BytesIO(file_bytes))
    sheets = {}
    for name in xls.sheet_names:
        df = xls.parse(name)
        # Drop completely empty rows/cols
        df.dropna(how="all", inplace=True)
        df.dropna(axis=1, how="all", inplace=True)
        df.reset_index(drop=True, inplace=True)
        sheets[name] = df
    return sheets


def detect_column_roles(df: pd.DataFrame):
    """Heuristically classify columns into date, category, numeric."""
    date_cols, cat_cols, num_cols = [], [], []
    date_keywords = {"date", "month", "year", "quarter", "period", "week", "day", "time"}

    for col in df.columns:
        s = df[col]
        col_lower = str(col).lower()
        # Already datetime
        if pd.api.types.is_datetime64_any_dtype(s):
            date_cols.append(col)
        # Numeric
        elif pd.api.types.is_numeric_dtype(s):
            # Small integer range that looks like a year → treat as category
            if s.dropna().between(1900, 2100).all() and s.nunique() <= 20:
                cat_cols.append(col)
            else:
                num_cols.append(col)
        # Object / string — try parsing as date if name hints at it
        elif s.dtype == object:
            if any(kw in col_lower for kw in date_keywords):
                try:
                    parsed = pd.to_datetime(s, errors="raise")
                    df[col] = parsed
                    date_cols.append(col)
                    continue
                except Exception:
                    pass
            cat_cols.append(col)

    return date_cols, cat_cols, num_cols


def summary_stats(df: pd.DataFrame, num_cols: list) -> pd.DataFrame:
    if not num_cols:
        return pd.DataFrame()
    stats = df[num_cols].describe().T
    stats.index.name = "Column"
    stats.columns = [c.capitalize() for c in stats.columns]
    return stats.round(2)


# ─── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🏛️ Ministry of Finance")
    st.markdown("### Nepal Fiscal Dashboard")
    st.divider()

    fiscal_year = st.selectbox(
        "Fiscal Year",
        options=[2080, 2079, 2078, 2077],
        format_func=lambda y: f"FY {y}-{str(y+1)[-2:]}",
    )

    NAV_OPTIONS = [
        "Overview", "Revenue", "Expenditure", "Debt & Deficit",
        "Economic Indicators", "Anusuchi 1", "Virement", "📂 Uploaded Data",
    ]
    selected_view = st.radio("View", NAV_OPTIONS, label_visibility="collapsed")

    st.divider()

    # ── Excel Upload ───────────────────────────────────────────────────────────
    st.markdown("**📤 Upload Excel Data**")
    uploaded_file = st.file_uploader(
        "Drop an .xlsx or .xls file",
        type=["xlsx", "xls"],
        label_visibility="collapsed",
    )
    if uploaded_file:
        st.success(f"✓ {uploaded_file.name}")

    st.divider()
    st.markdown("**Last Updated**")
    st.caption(datetime.now().strftime("%d %b %Y, %H:%M"))
    st.markdown("**Data Source**")
    st.caption("Ministry of Finance\nNepal Rastra Bank")


# ─── Load mock data ────────────────────────────────────────────────────────────
revenue_df, expenditure_df, budget, actuals, econ, debt = generate_data(fiscal_year)
total_revenue     = revenue_df.sum().sum()
total_expenditure = expenditure_df.sum().sum()
fiscal_deficit    = total_expenditure - total_revenue
gdp_estimate      = 298_00_000
deficit_pct       = (fiscal_deficit / gdp_estimate) * 100

# ─── Header ────────────────────────────────────────────────────────────────────
st.markdown(
    f"## 🏛️ Ministry of Finance, Nepal — Fiscal Dashboard &nbsp; `FY {fiscal_year}-{str(fiscal_year+1)[-2:]}`"
)
st.markdown("---")


# ═══════════════════════════════════════════════════════════════════════════════
# OVERVIEW
# ═══════════════════════════════════════════════════════════════════════════════
if selected_view == "Overview":
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Total Revenue", human_format(total_revenue),
                  delta="+8.3% YoY", delta_color="normal")
    with c2:
        st.metric("Total Expenditure", human_format(total_expenditure),
                  delta="+6.1% YoY", delta_color="inverse")
    with c3:
        st.metric("Fiscal Deficit", human_format(fiscal_deficit),
                  delta=f"{deficit_pct:.1f}% of GDP",
                  delta_color="inverse" if fiscal_deficit > 0 else "normal")
    with c4:
        st.metric("Debt-to-GDP", "~57.1%", delta="-0.4 pp YoY", delta_color="normal")

    st.markdown("---")
    col_l, col_r = st.columns(2)
    with col_l:
        st.markdown('<div class="section-header">Monthly Revenue vs Expenditure</div>', unsafe_allow_html=True)
        monthly = pd.DataFrame({
            "Month": revenue_df.index.strftime("%b '%y"),
            "Revenue": revenue_df.sum(axis=1),
            "Expenditure": expenditure_df.sum(axis=1),
        })
        # choose a suitable scale based on the largest value in either series
        factor, unit = scale_for_plot(monthly["Revenue"], monthly["Expenditure"])
        scaled_rev = monthly["Revenue"] / factor
        scaled_exp = monthly["Expenditure"] / factor
        fig = go.Figure()
        fig.add_trace(go.Bar(x=monthly["Month"], y=scaled_rev,
                             name="Revenue", marker_color="#00c78c", opacity=0.85,
                             hovertemplate="%{x}: " + monthly["Revenue"].map(human_format)))
        fig.add_trace(go.Bar(x=monthly["Month"], y=scaled_exp,
                             name="Expenditure", marker_color="#ff6b6b", opacity=0.85,
                             hovertemplate="%{x}: " + monthly["Expenditure"].map(human_format)))
        fig.update_layout(barmode="group", template="plotly_dark",
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          legend=dict(orientation="h", y=1.1), margin=dict(t=10, b=0),
                          yaxis_title=f"रू ({unit})")
        st.plotly_chart(fig, use_container_width=True)

    with col_r:
        st.markdown('<div class="section-header">Revenue Mix (Annual)</div>', unsafe_allow_html=True)
        rev_totals = revenue_df.sum()
        fig2 = px.pie(values=rev_totals.values, names=rev_totals.index,
                      color_discrete_sequence=px.colors.sequential.Teal, hole=0.45)
        fig2.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                           showlegend=True, margin=dict(t=0, b=0))
        st.plotly_chart(fig2, use_container_width=True)

    st.markdown('<div class="section-header">Cumulative Surplus / Deficit</div>', unsafe_allow_html=True)
    cumulative = (revenue_df.sum(axis=1) - expenditure_df.sum(axis=1)).cumsum()
    fig3 = go.Figure()
    fig3.add_trace(go.Scatter(
        x=revenue_df.index.strftime("%b '%y"), y=cumulative,
        fill="tozeroy", line=dict(color="#4facfe", width=2),
        fillcolor="rgba(79,172,254,0.15)", name="Cumulative Balance",
    ))
    fig3.add_hline(y=0, line_dash="dash", line_color="#ff6b6b")
    fig3.update_layout(template="plotly_dark",
                       paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                       yaxis_title="रू Crore", margin=dict(t=10, b=0))
    st.plotly_chart(fig3, use_container_width=True)


# ═══════════════════════════════════════════════════════════════════════════════
# REVENUE
# ═══════════════════════════════════════════════════════════════════════════════
elif selected_view == "Revenue":
    st.markdown('<div class="section-header">Revenue Streams — Budget vs Actuals</div>', unsafe_allow_html=True)
    budget_df = pd.DataFrame({
        "Source": list(budget.keys()),
        "Budget (रू Cr)": list(budget.values()),
        "Actual (रू Cr)": [actuals[k] for k in budget],
    })
    budget_df["Achievement (%)"] = (budget_df["Actual (रू Cr)"] / budget_df["Budget (रू Cr)"] * 100).round(1)
    budget_df["Gap (रू Cr)"] = budget_df["Actual (रू Cr)"] - budget_df["Budget (रू Cr)"]

    # scale the values for plotting
    factor, unit = scale_for_plot(budget_df["Budget (रू Cr)"], budget_df["Actual (रू Cr)"])
    fig = go.Figure()
    fig.add_trace(go.Bar(y=budget_df["Source"], x=budget_df["Budget (रू Cr)"]/factor,
                         name="Budget", orientation="h", marker_color="#4facfe", opacity=0.7,
                         hovertemplate="%{y}: " + budget_df["Budget (रू Cr)"].map(human_format)))
    fig.add_trace(go.Bar(y=budget_df["Source"], x=budget_df["Actual (रू Cr)"]/factor,
                         name="Actual", orientation="h", marker_color="#00c78c", opacity=0.9,
                         hovertemplate="%{y}: " + budget_df["Actual (रू Cr)"].map(human_format)))
    fig.update_layout(barmode="overlay", template="plotly_dark",
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      xaxis_title=f"रू ({unit})", margin=dict(t=10, b=0),
                      legend=dict(orientation="h", y=1.05))
    st.plotly_chart(fig, use_container_width=True)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown('<div class="section-header">Monthly Revenue Breakdown</div>', unsafe_allow_html=True)
        # scale all series in the area chart
        factor, unit = scale_for_plot(*[revenue_df[col] for col in revenue_df.columns])
        scaled = revenue_df / factor
        fig2 = px.area(scaled.reset_index(), x="index", y=scaled.columns.tolist(),
                       color_discrete_sequence=px.colors.qualitative.Bold)
        fig2.update_layout(template="plotly_dark",
                           paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                           xaxis_title="", yaxis_title=f"रू ({unit})",
                           legend=dict(orientation="h", y=-0.2), margin=dict(t=10, b=0))
        st.plotly_chart(fig2, use_container_width=True)

    with col2:
        st.markdown('<div class="section-header">Achievement Rate by Source</div>', unsafe_allow_html=True)
        colors = ["#00c78c" if x >= 100 else "#ff6b6b" for x in budget_df["Achievement (%)"]]
        fig3 = go.Figure(go.Bar(y=budget_df["Source"], x=budget_df["Achievement (%)"],
                                orientation="h", marker_color=colors))
        fig3.add_vline(x=100, line_dash="dash", line_color="#ffffff", opacity=0.5)
        fig3.update_layout(template="plotly_dark",
                           paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                           xaxis_title="Achievement %", margin=dict(t=10, b=0))
        st.plotly_chart(fig3, use_container_width=True)

    st.markdown('<div class="section-header">Detailed Revenue Table</div>', unsafe_allow_html=True)
    display_df = budget_df.copy()
    # convert crore‑based numbers into human-readable strings
    display_df["Budget (रू)"] = display_df["Budget (रू Cr)"].apply(
        lambda x: human_format(x))
    display_df["Actual (रू)"] = display_df["Actual (रू Cr)"].apply(
        lambda x: human_format(x))
    display_df["Gap (रू)"] = display_df["Gap (रू Cr)"].apply(
        lambda x: ("+" if x >= 0 else "-") + human_format(abs(x)))
    # drop the old columns after formatting
    display_df.drop(columns=["Budget (रू Cr)", "Actual (रू Cr)", "Gap (रू Cr)"], inplace=True)
    st.dataframe(display_df, use_container_width=True, hide_index=True)


# ═══════════════════════════════════════════════════════════════════════════════
# EXPENDITURE
# ═══════════════════════════════════════════════════════════════════════════════
elif selected_view == "Expenditure":
    st.markdown('<div class="section-header">Ministry-wise Expenditure</div>', unsafe_allow_html=True)
    exp_totals = expenditure_df.sum().sort_values(ascending=False)
    # apply scale based on highest total
    factor, unit = scale_for_plot(exp_totals.values)
    scaled_vals = exp_totals.values / factor
    col1, col2 = st.columns([3, 2])
    with col1:
        fig = px.bar(x=scaled_vals, y=exp_totals.index, orientation="h",
                     color=scaled_vals, color_continuous_scale="Reds",
                     labels={"x": f"रू ({unit})", "y": "Ministry"})
        fig.update_layout(template="plotly_dark",
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          coloraxis_showscale=False, margin=dict(t=10, b=0))
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        fig2 = px.pie(values=exp_totals.values, names=exp_totals.index, hole=0.4,
                      color_discrete_sequence=px.colors.sequential.RdBu)
        fig2.update_layout(template="plotly_dark",
                           paper_bgcolor="rgba(0,0,0,0)", margin=dict(t=0, b=0))
        st.plotly_chart(fig2, use_container_width=True)

    st.markdown('<div class="section-header">Monthly Expenditure Trend</div>', unsafe_allow_html=True)
    ministry = st.selectbox("Select Ministry", expenditure_df.columns.tolist())
    # determine scale using selected ministry
    factor, unit = scale_for_plot(expenditure_df[ministry])
    y_vals = expenditure_df[ministry] / factor
    fig3 = go.Figure()
    fig3.add_trace(go.Scatter(
        x=expenditure_df.index.strftime("%b '%y"), y=y_vals,
        mode="lines+markers", line=dict(color="#ff6b6b", width=2.5), marker=dict(size=7),
        fill="tozeroy", fillcolor="rgba(255,107,107,0.12)", name=ministry,
    ))
    avg = expenditure_df[ministry].mean()
    fig3.add_hline(y=avg/factor, line_dash="dash", line_color="#ffd166",
                   annotation_text=f"Avg: {human_format(avg)}", annotation_position="bottom right")
    fig3.update_layout(template="plotly_dark",
                       paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                       yaxis_title=f"रू ({unit})", margin=dict(t=10, b=0))
    st.plotly_chart(fig3, use_container_width=True)

    st.markdown('<div class="section-header">Expenditure Heatmap (Ministry × Month)</div>', unsafe_allow_html=True)
    heat_df = expenditure_df.copy()
    heat_df.index = heat_df.index.strftime("%b '%y")
    # scale heatmap values
    factor, unit = scale_for_plot(heat_df.values)
    heat_plot = (heat_df / factor).T
    fig4 = px.imshow(heat_plot, color_continuous_scale="YlOrRd", aspect="auto",
                     labels=dict(color=f"रू ({unit})"))
    fig4.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                       margin=dict(t=10, b=0))
    st.plotly_chart(fig4, use_container_width=True)


# ═══════════════════════════════════════════════════════════════════════════════
# DEBT & DEFICIT
# ═══════════════════════════════════════════════════════════════════════════════
elif selected_view == "Debt & Deficit":
    st.markdown('<div class="section-header">National Debt Profile</div>', unsafe_allow_html=True)
    col1, col2 = st.columns(2)
    # scale the debt numbers as well
    factor, unit = scale_for_plot(debt["Amount (रू Lakh Cr)"])
    scaled_amt = debt["Amount (रू Lakh Cr)"] / factor
    with col1:
        fig = px.bar(debt.assign(_scaled=scaled_amt), y="Category", x="_scaled", orientation="h",
                     color="_scaled", color_continuous_scale="Blues",
                     labels={"_scaled": f"Amount (रू {unit})"})
        fig.update_layout(template="plotly_dark",
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          coloraxis_showscale=False, margin=dict(t=10, b=0))
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        fig2 = px.pie(debt, names="Category", values=scaled_amt, hole=0.45,
                      color_discrete_sequence=px.colors.sequential.Blues_r)
        fig2.update_traces(text=[human_format(v) for v in debt["Amount (रू Lakh Cr)"]])
        fig2.update_layout(template="plotly_dark",
                           paper_bgcolor="rgba(0,0,0,0)", margin=dict(t=0, b=0))
        st.plotly_chart(fig2, use_container_width=True)

    st.markdown('<div class="section-header">Deficit Indicators (Quarterly)</div>', unsafe_allow_html=True)
    fig3 = make_subplots(specs=[[{"secondary_y": True}]])
    fig3.add_trace(go.Bar(x=econ["Quarter"], y=econ["Fiscal Deficit (% GDP)"],
                          name="Fiscal Deficit % GDP", marker_color="#ff6b6b"), secondary_y=False)
    fig3.add_trace(go.Bar(x=econ["Quarter"], y=econ["Revenue Deficit (% GDP)"],
                          name="Revenue Deficit % GDP", marker_color="#ffd166"), secondary_y=False)
    fig3.add_trace(go.Scatter(x=econ["Quarter"], y=econ["GDP Growth (%)"],
                              name="GDP Growth %", line=dict(color="#00c78c", width=3),
                              mode="lines+markers"), secondary_y=True)
    fig3.update_layout(barmode="group", template="plotly_dark",
                       paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                       legend=dict(orientation="h", y=1.1), margin=dict(t=30, b=0))
    fig3.update_yaxes(title_text="% of GDP", secondary_y=False)
    fig3.update_yaxes(title_text="GDP Growth (%)", secondary_y=True)
    st.plotly_chart(fig3, use_container_width=True)

    st.markdown('<div class="section-header">Debt-to-GDP Trajectory</div>', unsafe_allow_html=True)
    years = [f"FY{y}-{str(y+1)[-2:]}" for y in range(2018, fiscal_year + 1)]
    debt_gdp = [68.5, 70.2, 72.4, 89.1, 85.3, 82.1, 79.6, 77.2, 75.8][:len(years)]
    fig4 = go.Figure(go.Scatter(x=years, y=debt_gdp, mode="lines+markers",
                                line=dict(color="#4facfe", width=2.5),
                                fill="tozeroy", fillcolor="rgba(79,172,254,0.1)"))
    fig4.update_layout(template="plotly_dark",
                       paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                       yaxis_title="Debt-to-GDP (%)", margin=dict(t=10, b=0))
    st.plotly_chart(fig4, use_container_width=True)


# ═══════════════════════════════════════════════════════════════════════════════
# ECONOMIC INDICATORS
# ═══════════════════════════════════════════════════════════════════════════════
elif selected_view == "Economic Indicators":
    st.markdown('<div class="section-header">Key Macro Indicators (Quarterly)</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    latest = econ.iloc[-1]
    with c1:
        st.metric("GDP Growth", f"{latest['GDP Growth (%)']:.2f}%", delta="+0.4 pp")
    with c2:
        st.metric("Inflation (CPI)", f"{latest['Inflation (%)']:.2f}%", delta="-0.2 pp")
    with c3:
        st.metric("Fiscal Deficit", f"{latest['Fiscal Deficit (% GDP)']:.2f}% GDP", delta="-0.3 pp")
    with c4:
        st.metric("Revenue Deficit", f"{latest['Revenue Deficit (% GDP)']:.2f}% GDP", delta="-0.1 pp")
    st.markdown("---")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown('<div class="section-header">GDP Growth vs Inflation</div>', unsafe_allow_html=True)
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=econ["Quarter"], y=econ["GDP Growth (%)"],
                                 name="GDP Growth", line=dict(color="#00c78c", width=2.5),
                                 mode="lines+markers+text",
                                 text=[f"{v:.1f}%" for v in econ["GDP Growth (%)"]],
                                 textposition="top center"))
        fig.add_trace(go.Scatter(x=econ["Quarter"], y=econ["Inflation (%)"],
                                 name="Inflation", line=dict(color="#ff6b6b", width=2.5),
                                 mode="lines+markers+text",
                                 text=[f"{v:.1f}%" for v in econ["Inflation (%)"]],
                                 textposition="bottom center"))
        fig.update_layout(template="plotly_dark",
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          yaxis_title="%", margin=dict(t=10, b=0))
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        st.markdown('<div class="section-header">Deficit Indicators</div>', unsafe_allow_html=True)
        fig2 = go.Figure()
        fig2.add_trace(go.Bar(x=econ["Quarter"], y=econ["Fiscal Deficit (% GDP)"],
                              name="Fiscal Deficit", marker_color="#ff6b6b", opacity=0.85))
        fig2.add_trace(go.Bar(x=econ["Quarter"], y=econ["Revenue Deficit (% GDP)"],
                              name="Revenue Deficit", marker_color="#ffd166", opacity=0.85))
        fig2.update_layout(barmode="group", template="plotly_dark",
                           paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                           yaxis_title="% of GDP", margin=dict(t=10, b=0))
        st.plotly_chart(fig2, use_container_width=True)

    st.markdown('<div class="section-header">Quarterly Data Table</div>', unsafe_allow_html=True)
    st.dataframe(econ.set_index("Quarter"), use_container_width=True)

    st.markdown('<div class="section-header">Indicator Correlation Matrix</div>', unsafe_allow_html=True)
    numeric_cols = ["GDP Growth (%)", "Inflation (%)", "Fiscal Deficit (% GDP)", "Revenue Deficit (% GDP)"]
    corr = econ[numeric_cols].corr()
    fig3 = px.imshow(corr, text_auto=".2f", color_continuous_scale="RdBu_r", zmin=-1, zmax=1)
    fig3.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                       margin=dict(t=10, b=0))
    st.plotly_chart(fig3, use_container_width=True)


# ═══════════════════════════════════════════════════════════════════════════════
# UPLOADED DATA
# ═══════════════════════════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════════════════════════
# ANUSUCHI 1 — आय व्ययको विवरण
# ═══════════════════════════════════════════════════════════════════════════════
elif selected_view == "Anusuchi 1":
    a1 = generate_anusuchi1()

    st.markdown("## अनुसूची – १ &nbsp; आय व्ययको विवरण")
    st.caption(f"आर्थिक वर्ष २०८२/८३ &nbsp;|&nbsp; रकम: रू लाखमा")
    st.markdown("---")

    # ── KPI row ────────────────────────────────────────────────────────────────
    totals = a1[a1["समूह"] == "total"].iloc[-1] if not a1[a1["समूह"] == "total"].empty else None
    rev_row  = a1[a1["क्र"] == 8].iloc[0]
    exp_row  = a1[a1["क्र"] == 9].iloc[0]
    bal_row  = a1[a1["क्र"] == 13].iloc[0]

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.metric("कुल राजस्व + अनुदान (FY 82/83)",
                  human_format(rev_row["२०८२/८३ लक्ष्य"] / 100),
                  delta=f"संशोधित: {human_format(rev_row['२०८१/८२ संशोधित']/100)}")
    with k2:
        st.metric("कुल खर्च (FY 82/83)",
                  human_format(exp_row["२०८२/८३ लक्ष्य"] / 100),
                  delta=f"संशोधित: {human_format(exp_row['२०८१/८२ संशोधित']/100)}",
                  delta_color="inverse")
    with k3:
        deficit = bal_row["२०८२/८३ लक्ष्य"]
        st.metric("बजेट बचत / न्यून",
                  human_format(abs(deficit) / 100),
                  delta="न्यून (Deficit)" if deficit > 0 else "बचत (Surplus)",
                  delta_color="inverse" if deficit > 0 else "normal")
    with k4:
        total_foreign = a1[a1["क्र"] == 8]["वैदेशिक अनुदान"].iloc[0] + a1[a1["क्र"] == 9]["वैदेशिक ऋण"].iloc[0]
        st.metric("वैदेशिक सहायता (अनुदान + ऋण)",
                  human_format(total_foreign / 100))

    st.markdown("---")

    # ── Multi-year comparison: Revenue & Expenditure ───────────────────────────
    col_l, col_r = st.columns(2)

    with col_l:
        st.markdown('<div class="section-header">राजस्व तथा खर्च — तीन वर्ष तुलना</div>', unsafe_allow_html=True)
        compare_items = ["राजस्व (२+३+४)", "अनुदान", "चालु", "पुँजीगत", "वित्तीय हस्तान्तरण"]
        cdf = a1[a1["विवरण"].isin(compare_items)].set_index("विवरण")
        years = ["२०८०/८१ यथार्थ", "२०८१/८२ संशोधित", "२०८२/८३ लक्ष्य"]
        colors = ["#4facfe", "#00c78c", "#ffd166"]
        fig_cmp = go.Figure()
        for i, yr in enumerate(years):
            fig_cmp.add_trace(go.Bar(
                name=yr, x=cdf.index, y=cdf[yr] / 100,
                marker_color=colors[i], opacity=0.85,
                hovertemplate="%{x}: रू %{y:.0f} Cr",
            ))
        fig_cmp.update_layout(
            barmode="group", template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            yaxis_title="रू Crore", legend=dict(orientation="h", y=1.1),
            margin=dict(t=10, b=80), xaxis_tickangle=-30,
        )
        st.plotly_chart(fig_cmp, use_container_width=True)

    with col_r:
        st.markdown('<div class="section-header">खर्चको संरचना — FY २०८२/८३</div>', unsafe_allow_html=True)
        exp_breakdown = a1[a1["विवरण"].isin(["चालु", "पुँजीगत", "वित्तीय हस्तान्तरण"])]
        fig_pie = px.pie(
            values=exp_breakdown["२०८२/८३ लक्ष्य"],
            names=exp_breakdown["विवरण"],
            hole=0.45,
            color_discrete_sequence=["#ff6b6b", "#ffd166", "#a78bfa"],
        )
        fig_pie.update_layout(
            template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
            margin=dict(t=0, b=0),
        )
        st.plotly_chart(fig_pie, use_container_width=True)

    # ── Revenue breakdown ──────────────────────────────────────────────────────
    st.markdown('<div class="section-header">राजस्वको स्रोत (FY २०८२/८३ लक्ष्य)</div>', unsafe_allow_html=True)
    rev_items = a1[a1["विवरण"].isin(["कर", "अन्य राजस्व", "विविध प्राप्ति", "अनुदान"])]
    fig_rev = go.Figure()
    fig_rev.add_trace(go.Bar(
        x=rev_items["विवरण"],
        y=rev_items["२०८०/८१ यथार्थ"] / 100,
        name="२०८०/८१ यथार्थ", marker_color="#4facfe", opacity=0.7,
    ))
    fig_rev.add_trace(go.Bar(
        x=rev_items["विवरण"],
        y=rev_items["२०८१/८२ संशोधित"] / 100,
        name="२०८१/८२ संशोधित", marker_color="#00c78c", opacity=0.8,
    ))
    fig_rev.add_trace(go.Bar(
        x=rev_items["विवरण"],
        y=rev_items["२०८२/८३ लक्ष्य"] / 100,
        name="२०८२/८३ लक्ष्य", marker_color="#ffd166", opacity=0.9,
    ))
    fig_rev.update_layout(
        barmode="group", template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        yaxis_title="रू Crore", legend=dict(orientation="h", y=1.08),
        margin=dict(t=10, b=0),
    )
    st.plotly_chart(fig_rev, use_container_width=True)

    # ── Funding source waterfall (FY 2082/83) ─────────────────────────────────
    st.markdown('<div class="section-header">वित्त पोषणको स्रोत — FY २०८२/८३</div>', unsafe_allow_html=True)
    src_labels = ["नेपाल सरकार", "वैदेशिक अनुदान", "वैदेशिक ऋण"]
    exp_row9 = a1[a1["क्र"] == 9].iloc[0]
    src_vals  = [exp_row9["नेपाल सरकार"], exp_row9["वैदेशिक अनुदान"], abs(exp_row9["वैदेशिक ऋण"])]
    fig_src = go.Figure(go.Bar(
        x=src_labels, y=[v / 100 for v in src_vals],
        marker_color=["#00c78c", "#4facfe", "#ffd166"],
        text=[human_format(v / 100) for v in src_vals],
        textposition="outside",
    ))
    fig_src.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", yaxis_title="रू Crore",
        margin=dict(t=30, b=0),
    )
    st.plotly_chart(fig_src, use_container_width=True)

    # ── Full statement table ───────────────────────────────────────────────────
    st.markdown('<div class="section-header">पूर्ण विवरण तालिका (रू लाखमा)</div>', unsafe_allow_html=True)
    display_a1 = a1.drop(columns=["समूह"]).copy()
    display_a1 = display_a1.rename(columns={"क्र": "क्र.सं."})
    st.dataframe(display_a1, use_container_width=True, hide_index=True)


elif selected_view == "Virement":
    # keep virement data across uploads in session state keyed by fiscal year
    if "virement_data" not in st.session_state:
        st.session_state["virement_data"] = {}  # fy_str -> DataFrame

    vfile = st.file_uploader(
        "Upload virement Excel",
        type=["xlsx", "xls"],
        label_visibility="collapsed",
        key="virement_uploader",
    )

    if vfile:
        st.success(f"✓ {vfile.name}")
        vf_bytes = vfile.read()
        try:
            import tempfile, os
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=vfile.name)
            tmp.write(vf_bytes)
            tmp.close()
            df_v = virement.load_virement(tmp.name)
            os.unlink(tmp.name)
            # split by fiscal year within this file and store each
            yrs = sorted(df_v["BUD_YEAR"].dropna().unique())
            for fy in yrs:
                st.session_state["virement_data"][fy] = (
                    df_v[df_v["BUD_YEAR"] == fy].copy()
                )
            st.success(f"Stored years: {', '.join(str(y) for y in yrs)}")
        except Exception as e:
            st.error(f"Error loading virement file: {e}")

    if st.session_state["virement_data"]:
        chosen_fy = st.selectbox(
            "Fiscal year",
            options=list(st.session_state["virement_data"].keys()),
        )
        df_v = st.session_state["virement_data"][chosen_fy]
        st.markdown(f"**Records for FY {chosen_fy}:** {len(df_v):,}")
        st.dataframe(df_v.head(), use_container_width=True)

        st.markdown("**Summary by ministry**")
        st.dataframe(virement.summarize_by_ministry(df_v))

        st.markdown("**Overall metrics**")
        metrics = virement.summary_metrics(df_v)
        col1, col2, col3 = st.columns(3)
        col1.metric("Records", f"{metrics['count_records']:,}")
        col2.metric("Total Deducted", human_format(metrics['total_deducted']/1e5))
        col3.metric("Total Added", human_format(metrics['total_added']/1e5))

        st.plotly_chart(virement.plot_added_vs_deducted(df_v), use_container_width=True)

        st.markdown("**Top sub‑projects by net movement**")
        fig_sub = virement.plot_by_sub_project(df_v, top_n=15)
        if fig_sub is not None:
            st.plotly_chart(fig_sub, use_container_width=True)
        else:
            st.info("No data available for sub‑project breakdown.")

        # optionally fetch and display PDF annexes
        st.markdown("---")
        st.markdown("### Budget annexes from PDF")
        pdf_url = st.text_input("PDF URL", key="annex_url")
        if pdf_url:
            try:
                pdf_bytes = pdf_utils.fetch_pdf(pdf_url)
                annexes = pdf_utils.extract_annexes(pdf_bytes)
                if annexes:
                    for title, content in annexes.items():
                        st.subheader(title)
                        # show first 1000 chars to avoid overwhelming the page
                        st.text(content[:1000])
                else:
                    st.info("No annex headings found in PDF.")
            except Exception as e:
                st.error(f"Error fetching annexes: {e}")
    else:
        st.info("Upload a virement Excel file to analyse.")

elif selected_view == "📂 Uploaded Data":

    if uploaded_file is None:
        # ── Empty state ────────────────────────────────────────────────────────
        st.markdown("""
        <div class="upload-box">
            <h3>📤 Upload an Excel file to visualize your data</h3>
            <p>Use the <strong>Upload Excel Data</strong> panel in the sidebar to get started.</p>
        </div>
        """, unsafe_allow_html=True)

        st.markdown("**Supported formats:** `.xlsx`, `.xls` &nbsp;|&nbsp; **Multi-sheet:** yes")
        st.markdown("---")
        st.markdown("#### Example file structures that work well")

        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown("**Time-series**")
            st.dataframe(pd.DataFrame({
                "Month":   ["Jan-24", "Feb-24", "Mar-24"],
                "Revenue": [142000, 158000, 167000],
                "Expense": [130000, 144000, 152000],
            }), hide_index=True)
        with col2:
            st.markdown("**Category breakdown**")
            st.dataframe(pd.DataFrame({
                "Ministry":  ["Health", "Defence", "Education"],
                "Budget":    [85000, 220000, 110000],
                "Actual":    [78000, 215000, 104000],
            }), hide_index=True)
        with col3:
            st.markdown("**Key indicators**")
            st.dataframe(pd.DataFrame({
                "Quarter": ["Q1", "Q2", "Q3"],
                "GDP (%)": [6.2, 6.8, 7.1],
                "CPI (%)": [5.1, 4.8, 4.4],
            }), hide_index=True)

    else:
        # ── File loaded ────────────────────────────────────────────────────────
        file_bytes = uploaded_file.read()
        sheets = parse_excel(file_bytes, uploaded_file.name)

        st.markdown(f'<div class="section-header">📂 {uploaded_file.name}</div>',
                    unsafe_allow_html=True)

        # Sheet selector
        sheet_name = st.selectbox(
            "Sheet",
            list(sheets.keys()),
            format_func=lambda s: f"📋 {s}",
        ) if len(sheets) > 1 else list(sheets.keys())[0]

        df = sheets[sheet_name].copy()
        date_cols, cat_cols, num_cols = detect_column_roles(df)

        # ── Dataset stats ──────────────────────────────────────────────────────
        info_cols = st.columns(4)
        info_cols[0].metric("Rows", f"{len(df):,}")
        info_cols[1].metric("Columns", len(df.columns))
        info_cols[2].metric("Numeric cols", len(num_cols))
        info_cols[3].metric("Sheets", len(sheets))

        st.markdown("---")

        # ── Chart builder ──────────────────────────────────────────────────────
        st.markdown('<div class="section-header">Chart Builder</div>', unsafe_allow_html=True)

        cfg_col1, cfg_col2, cfg_col3, cfg_col4 = st.columns([2, 2, 2, 2])

        # Determine sensible defaults
        x_options  = date_cols + cat_cols + num_cols
        default_x  = x_options[0] if x_options else None
        default_ys = num_cols[:4] if num_cols else []

        # Auto-suggest chart type
        if date_cols:
            default_chart = "Line"
        elif cat_cols and num_cols:
            default_chart = "Bar"
        else:
            default_chart = "Scatter"

        with cfg_col1:
            chart_type = st.selectbox(
                "Chart type",
                ["Bar", "Line", "Area", "Scatter", "Pie / Donut", "Heatmap"],
                index=["Bar", "Line", "Area", "Scatter", "Pie / Donut", "Heatmap"].index(default_chart),
            )
        with cfg_col2:
            x_col = st.selectbox("X-axis / Label", x_options, index=0) if x_options else None
        with cfg_col3:
            if chart_type == "Pie / Donut":
                y_cols = [st.selectbox("Value column", num_cols)] if num_cols else []
            else:
                y_cols = st.multiselect("Y-axis columns", num_cols, default=default_ys)
        with cfg_col4:
            color_col = st.selectbox(
                "Color by (optional)",
                ["— none —"] + cat_cols,
            )
            color_col = None if color_col == "— none —" else color_col

        if not num_cols:
            st.warning("No numeric columns detected. Please check your file.")
        elif not x_col:
            st.warning("No usable X-axis column found.")
        elif chart_type != "Pie / Donut" and not y_cols:
            st.info("Select at least one Y-axis column above.")
        else:
            # ── Render chart ───────────────────────────────────────────────────
            x_vals = df[x_col].astype(str) if not pd.api.types.is_numeric_dtype(df[x_col]) else df[x_col]

            LAYOUT = dict(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                legend=dict(orientation="h", y=1.08),
                margin=dict(t=20, b=0),
            )

            if chart_type == "Bar":
                fig = go.Figure()
                palette = px.colors.qualitative.Bold
                for i, col in enumerate(y_cols):
                    fig.add_trace(go.Bar(
                        x=x_vals, y=df[col], name=col,
                        marker_color=palette[i % len(palette)],
                    ))
                fig.update_layout(barmode="group", xaxis_title=x_col,
                                  yaxis_title="Value", **LAYOUT)

            elif chart_type == "Line":
                fig = go.Figure()
                palette = ["#4facfe", "#00c78c", "#ffd166", "#ff6b6b", "#a78bfa", "#f59e0b"]
                for i, col in enumerate(y_cols):
                    fig.add_trace(go.Scatter(
                        x=x_vals, y=df[col], name=col, mode="lines+markers",
                        line=dict(color=palette[i % len(palette)], width=2.5),
                        marker=dict(size=6),
                    ))
                fig.update_layout(xaxis_title=x_col, yaxis_title="Value", **LAYOUT)

            elif chart_type == "Area":
                fig = go.Figure()
                palette = ["#4facfe", "#00c78c", "#ffd166", "#ff6b6b", "#a78bfa"]
                for i, col in enumerate(y_cols):
                    fig.add_trace(go.Scatter(
                        x=x_vals, y=df[col], name=col,
                        mode="lines", fill="tonexty" if i > 0 else "tozeroy",
                        line=dict(color=palette[i % len(palette)], width=1.5),
                        fillcolor=f"rgba({int(palette[i % len(palette)][1:3],16)},"
                                  f"{int(palette[i % len(palette)][3:5],16)},"
                                  f"{int(palette[i % len(palette)][5:7],16)},0.2)",
                    ))
                fig.update_layout(xaxis_title=x_col, yaxis_title="Value", **LAYOUT)

            elif chart_type == "Scatter":
                if len(y_cols) >= 2:
                    fig = px.scatter(df, x=y_cols[0], y=y_cols[1],
                                     color=color_col,
                                     hover_name=x_col if x_col else None,
                                     color_discrete_sequence=px.colors.qualitative.Bold,
                                     size_max=15)
                else:
                    fig = px.scatter(df, x=x_vals, y=y_cols[0],
                                     color=color_col,
                                     color_discrete_sequence=px.colors.qualitative.Bold)
                fig.update_layout(**LAYOUT)

            elif chart_type == "Pie / Donut":
                val_col = y_cols[0]
                fig = px.pie(df, names=df[x_col].astype(str), values=val_col, hole=0.42,
                             color_discrete_sequence=px.colors.qualitative.Bold)
                fig.update_layout(**LAYOUT)

            elif chart_type == "Heatmap":
                if len(y_cols) >= 2:
                    heat_data = df.set_index(x_col)[y_cols] if x_col else df[y_cols]
                    fig = px.imshow(heat_data.T, color_continuous_scale="YlOrRd",
                                    aspect="auto", labels=dict(color="Value"))
                    fig.update_layout(**LAYOUT)
                else:
                    st.info("Select at least 2 Y-axis columns for a heatmap.")
                    fig = None

            if fig:
                st.plotly_chart(fig, use_container_width=True)

        st.markdown("---")

        # ── Secondary auto-charts ──────────────────────────────────────────────
        if num_cols and (date_cols or cat_cols):
            axis_col = (date_cols + cat_cols)[0]
            top_n = min(len(num_cols), 3)

            auto_col1, auto_col2 = st.columns(2)
            with auto_col1:
                st.markdown('<div class="section-header">Column Totals</div>', unsafe_allow_html=True)
                totals = df[num_cols].sum().sort_values(ascending=False)
                fig_t = px.bar(x=totals.index, y=totals.values,
                               color=totals.values, color_continuous_scale="Teal",
                               labels={"x": "Column", "y": "Total"})
                fig_t.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                                    plot_bgcolor="rgba(0,0,0,0)", coloraxis_showscale=False,
                                    margin=dict(t=10, b=0))
                st.plotly_chart(fig_t, use_container_width=True)

            with auto_col2:
                st.markdown('<div class="section-header">Share of Totals</div>', unsafe_allow_html=True)
                fig_p = px.pie(values=totals.values, names=totals.index, hole=0.45,
                               color_discrete_sequence=px.colors.qualitative.Pastel)
                fig_p.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                                    margin=dict(t=0, b=0))
                st.plotly_chart(fig_p, use_container_width=True)

        # ── Summary stats ──────────────────────────────────────────────────────
        if num_cols:
            st.markdown('<div class="section-header">Summary Statistics</div>', unsafe_allow_html=True)
            st.dataframe(summary_stats(df, num_cols), use_container_width=True)

        # ── Raw data preview ───────────────────────────────────────────────────
        with st.expander("🔍 Raw Data Preview", expanded=False):
            st.dataframe(df, use_container_width=True, hide_index=True)


# ─── Footer ────────────────────────────────────────────────────────────────────
st.markdown("---")
st.markdown(
    "<div style='text-align:center; color:#4a5568; font-size:0.8rem;'>"
    "Ministry of Finance, Nepal Fiscal Dashboard &nbsp;|&nbsp; Data is simulated for demonstration purposes"
    "</div>",
    unsafe_allow_html=True,
)
