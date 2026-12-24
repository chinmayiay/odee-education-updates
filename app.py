"""ODEE Education Updates Dashboard (Streamlit).

Run locally:
    streamlit run app.py
"""

from datetime import datetime, timedelta
import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

import config
from utils.logger import today_ist_str

# ---------------------------------------------------------------------------
# Page Config & ODEE Branding CSS
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="ODEE Education Updates Dashboard",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    f"""
    <style>
      .stApp {{
        background-color: {config.BRAND_BG};
        color: {config.BRAND_TEXT};
      }}
      .odee-header {{
        background: linear-gradient(120deg, {config.BRAND_PRIMARY} 0%, #0E52B5 70%, {config.BRAND_ACCENT} 100%);
        padding: 1.5rem 2rem;
        border-radius: 12px;
        color: #FFFFFF;
        margin-bottom: 1.25rem;
      }}
      .odee-header h1 {{
        margin: 0;
        font-size: 1.85rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        color: #FFFFFF;
      }}
      .odee-header p {{
        margin: 0.35rem 0 0 0;
        font-size: 0.96rem;
        opacity: 0.93;
        color: #FFFFFF;
      }}
      .kpi-card {{
        background: {config.BRAND_SURFACE};
        border: 1px solid #E2E8F0;
        border-top: 4px solid {config.BRAND_PRIMARY};
        border-radius: 10px;
        padding: 1rem 1.2rem;
        text-align: left;
      }}
      .kpi-card.accent {{
        border-top-color: {config.BRAND_ACCENT};
      }}
      .kpi-label {{
        font-size: 0.80rem;
        font-weight: 600;
        color: #475569;
        text-transform: uppercase;
        letter-spacing: 0.04em;
      }}
      .kpi-value {{
        font-size: 2rem;
        font-weight: 700;
        color: {config.BRAND_PRIMARY};
        margin-top: 0.25rem;
        line-height: 1.1;
      }}
      .kpi-sub {{
        font-size: 0.78rem;
        color: #64748B;
        margin-top: 0.25rem;
      }}
      .badge-verified {{
        display: inline-block;
        background: #E0F7FA;
        color: #006064;
        padding: 2px 8px;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
      }}
      .badge-unverified {{
        display: inline-block;
        background: #FFF3E0;
        color: #E65100;
        padding: 2px 8px;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
      }}
      .update-card {{
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-left: 5px solid {config.BRAND_ACCENT};
        border-radius: 8px;
        padding: 0.95rem 1.15rem;
        margin-bottom: 0.75rem;
      }}
    </style>
    """,
    unsafe_allow_html=True,
)


def load_database(path: Path = config.DB_FILE):
    if not path.exists():
        return {"meta": {}, "notifications": {}}
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        st.error(f"Could not read database file `{path}`: {exc}")
        return {"meta": {}, "notifications": {}}


def build_dataframe(db_data: dict) -> pd.DataFrame:
    records = list(db_data.get("notifications", {}).values())
    if not records:
        return pd.DataFrame()
    df = pd.DataFrame(records)
    # Normalize columns
    for col in [
        "board", "sub_board", "title", "category", "classes_display",
        "published_date", "detected_date", "detected_at", "summary",
        "url", "pdf_url", "verification_note",
    ]:
        if col not in df.columns:
            df[col] = ""
    if "content_verified" not in df.columns:
        df["content_verified"] = False
    if "classes" not in df.columns:
        df["classes"] = [[] for _ in range(len(df))]

    df["official_link"] = df["pdf_url"].where(df["pdf_url"].astype(str).str.len() > 0, df["url"])
    df["detected_dt"] = pd.to_datetime(df["detected_date"], errors="coerce")
    df["pub_dt"] = pd.to_datetime(df["published_date"], errors="coerce")
    return df.sort_values(by="detected_at", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.markdown(
    """
    <div class="odee-header">
      <h1>🎓 ODEE Education Updates Dashboard</h1>
      <p>Official-source monitoring for Karnataka State Board (KSEAB / PUE / DSERT), CBSE, and ICSE / ISC (CISCE)</p>
    </div>
    """,
    unsafe_allow_html=True,
)

db_data = load_database()
meta = db_data.get("meta", {})
df = build_dataframe(db_data)

if df.empty:
    st.info(
        "No notifications recorded yet. Run `python main.py --seed` (or `python main.py`) "
        "in your terminal to fetch the latest official board announcements."
    )
    st.stop()

# ---------------------------------------------------------------------------
# Sidebar Filters
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(f"<h3 style='color:{config.BRAND_PRIMARY};margin-top:0;'>🔎 Filter Updates</h3>", unsafe_allow_html=True)

    search_query = st.text_input("Search title or summary", placeholder="e.g., timetable, SSLC, practical...")

    boards = sorted(df["board"].dropna().unique().tolist())
    sel_boards = st.multiselect("Board", options=boards, default=boards)

    all_classes = sorted({c for cls_list in df["classes"] if isinstance(cls_list, list) for c in cls_list})
    sel_classes = st.multiselect("Class (exact match)", options=all_classes, default=[])

    categories = sorted(df["category"].dropna().unique().tolist())
    sel_categories = st.multiselect("Category", options=categories, default=[])

    verified_only = st.checkbox("Verified PDF text only", value=False)

    st.markdown("---")
    date_basis = st.radio("Date filter basis", options=["Detection Date", "Publication Date"], index=0)
    date_col = "detected_dt" if date_basis == "Detection Date" else "pub_dt"
    valid_dates = df[date_col].dropna()
    date_range = None
    if not valid_dates.empty:
        min_d = valid_dates.min().date()
        max_d = valid_dates.max().date()
        default_start = min(min_d, max_d - timedelta(days=30)) if date_basis == "Publication Date" else min_d
        date_range = st.date_input(
            f"{date_basis} range",
            value=(min_d if default_start < min_d else default_start, max_d),
            min_value=min_d,
            max_value=max_d,
        )

    st.markdown("---")
    st.caption(f"**Last check:** {meta.get('last_run_ist', 'Unknown')}")
    st.caption(f"**Total runs logged:** {meta.get('total_runs', 0)}")
    if st.button("🔄 Reload data"):
        st.rerun()

# Apply filters
filtered = df.copy()
if sel_boards:
    filtered = filtered[filtered["board"].isin(sel_boards)]
if sel_classes:
    filtered = filtered[filtered["classes"].apply(lambda cl: isinstance(cl, list) and any(c in sel_classes for c in cl))]
if sel_categories:
    filtered = filtered[filtered["category"].isin(sel_categories)]
if verified_only:
    filtered = filtered[filtered["content_verified"] == True]  # noqa: E712
if search_query.strip():
    q = search_query.strip().lower()
    filtered = filtered[
        filtered["title"].str.lower().str.contains(q, na=False)
        | filtered["summary"].str.lower().str.contains(q, na=False)
        | filtered["sub_board"].str.lower().str.contains(q, na=False)
    ]
if date_range and isinstance(date_range, (list, tuple)) and len(date_range) == 2:
    start_d, end_d = date_range
    # Keep rows with missing pub_dt when user hasn't narrowed, or filter strictly if valid
    filtered = filtered[
        filtered[date_col].notna()
        & (filtered[date_col].dt.date >= start_d)
        & (filtered[date_col].dt.date <= end_d)
    ]

# ---------------------------------------------------------------------------
# KPI Cards
# ---------------------------------------------------------------------------
today_str = today_ist_str()
total_detected = len(df)
new_today = int((df["detected_date"] == today_str).sum())
verified_count = int(df["content_verified"].sum())
showing_count = len(filtered)

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Total Detected</div>'
        f'<div class="kpi-value">{total_detected}</div>'
        f'<div class="kpi-sub">All tracked official updates</div></div>',
        unsafe_allow_html=True,
    )
with c2:
    st.markdown(
        f'<div class="kpi-card accent"><div class="kpi-label">New Today (IST)</div>'
        f'<div class="kpi-value">{new_today}</div>'
        f'<div class="kpi-sub">{today_str}</div></div>',
        unsafe_allow_html=True,
    )
with c3:
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-label">PDF Verified</div>'
        f'<div class="kpi-value">{verified_count}</div>'
        f'<div class="kpi-sub">Text extracted via PyMuPDF</div></div>',
        unsafe_allow_html=True,
    )
with c4:
    st.markdown(
        f'<div class="kpi-card accent"><div class="kpi-label">Matching Filters</div>'
        f'<div class="kpi-value">{showing_count}</div>'
        f'<div class="kpi-sub">Across {filtered["board"].nunique() if not filtered.empty else 0} board(s)</div></div>',
        unsafe_allow_html=True,
    )

st.markdown("")

# ---------------------------------------------------------------------------
# Charts Row
# ---------------------------------------------------------------------------
if not filtered.empty:
    ch1, ch2, ch3 = st.columns(3)

    with ch1:
        board_counts = filtered["board"].value_counts().reset_index()
        board_counts.columns = ["Board", "Count"]
        fig_board = px.bar(
            board_counts,
            x="Board",
            y="Count",
            title="Board-wise Notifications",
            color="Board",
            color_discrete_sequence=[config.BRAND_PRIMARY, config.BRAND_ACCENT, "#1F6FB2"],
        )
        fig_board.update_layout(showlegend=False, height=300, margin=dict(l=10, r=10, t=42, b=10), plot_bgcolor="#FFFFFF")
        st.plotly_chart(fig_board, use_container_width=True)

    with ch2:
        class_rows = []
        for cls_list in filtered["classes"]:
            if isinstance(cls_list, list):
                for c in cls_list:
                    class_rows.append(c)
        if class_rows:
            cls_df = pd.Series(class_rows).value_counts().head(8).reset_index()
            cls_df.columns = ["Class", "Count"]
            fig_cls = px.bar(
                cls_df,
                x="Count",
                y="Class",
                orientation="h",
                title="Class-wise Distribution",
                color_discrete_sequence=[config.BRAND_ACCENT],
            )
            fig_cls.update_layout(height=300, margin=dict(l=10, r=10, t=42, b=10), yaxis=dict(autorange="reversed"), plot_bgcolor="#FFFFFF")
            st.plotly_chart(fig_cls, use_container_width=True)

    with ch3:
        cat_counts = filtered["category"].value_counts().head(8).reset_index()
        cat_counts.columns = ["Category", "Count"]
        fig_cat = px.bar(
            cat_counts,
            x="Count",
            y="Category",
            orientation="h",
            title="Category-wise Breakdown",
            color_discrete_sequence=[config.BRAND_PRIMARY],
        )
        fig_cat.update_layout(height=300, margin=dict(l=10, r=10, t=42, b=10), yaxis=dict(autorange="reversed"), plot_bgcolor="#FFFFFF")
        st.plotly_chart(fig_cat, use_container_width=True)

# ---------------------------------------------------------------------------
# Latest Announcements (Cards & Table Tabs)
# ---------------------------------------------------------------------------
st.markdown(f"<h3 style='color:{config.BRAND_PRIMARY};'>📢 Official Announcements ({len(filtered)})</h3>", unsafe_allow_html=True)

tab_cards, tab_table, tab_health = st.tabs(["Card View", "Table View", "Last Run Health"])

with tab_cards:
    if filtered.empty:
        st.warning("No announcements match your current filters.")
    else:
        for _, row in filtered.head(40).iterrows():
            badge = (
                '<span class="badge-verified">✓ PDF Verified</span>'
                if row["content_verified"]
                else '<span class="badge-unverified">! Content Not Verified</span>'
            )
            link = row["official_link"]
            st.markdown(
                f"""
                <div class="update-card">
                  <div style="font-size:0.78rem;color:{config.BRAND_PRIMARY};font-weight:700;">
                    {row['board']} ({row['sub_board']}) &nbsp;•&nbsp; {row['category']} &nbsp;•&nbsp; {row['classes_display']} &nbsp; {badge}
                  </div>
                  <div style="font-size:1.02rem;font-weight:700;color:{config.BRAND_TEXT};margin:4px 0 6px 0;">
                    {row['title']}
                  </div>
                  <div style="font-size:0.88rem;color:#334E68;line-height:1.45;margin-bottom:6px;">
                    {row['summary']}
                  </div>
                  <div style="font-size:0.78rem;color:#64748B;">
                    <strong>Published:</strong> {row['published_date']} &nbsp;|&nbsp;
                    <strong>Detected:</strong> {row['detected_at']} &nbsp;|&nbsp;
                    <a href="{link}" target="_blank" style="color:{config.BRAND_PRIMARY};font-weight:700;text-decoration:none;">
                      Official Notification ↗
                    </a>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

with tab_table:
    if filtered.empty:
        st.warning("No announcements match your current filters.")
    else:
        display_df = filtered[[
            "board", "sub_board", "classes_display", "category",
            "title", "published_date", "detected_date", "content_verified", "official_link",
        ]].rename(columns={
            "board": "Board",
            "sub_board": "Portal",
            "classes_display": "Class(es)",
            "category": "Category",
            "title": "Notification Title",
            "published_date": "Published Date",
            "detected_date": "Detected Date",
            "content_verified": "PDF Verified",
            "official_link": "Official URL",
        })
        st.dataframe(
            display_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Official URL": st.column_config.LinkColumn("Official URL", display_text="Open ↗"),
            },
        )

with tab_health:
    last_summary = meta.get("last_run_summary", {})
    if not last_summary:
        st.info("No run summary recorded yet.")
    else:
        st.json(last_summary)
        failed = last_summary.get("sites_failed", [])
        if failed:
            st.warning("Portals that failed during the last run (will retry automatically next run): " + ", ".join(failed))
        else:
            st.success("All configured official portals responded successfully on the last run.")

st.markdown("---")
st.caption(
    "ODEE Education Updates Automation System • Data sourced strictly from official government/board portals "
    "(KSEAB, PUE, DSERT, CBSE, CISCE). Always verify critical dates directly on the linked official PDF."
)

