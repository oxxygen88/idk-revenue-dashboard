
import math
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ============================================================
# APP CONFIG
# ============================================================
st.set_page_config(
    page_title="IDK Revenue & Purchase Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

SALES_REQUIRED = [
    "date","month_id","nama_barang","supplier","subdept",
    "kel_barang","sub_kel","qty","hrg_jual","subtotal"
]
PURCHASE_REQUIRED = [
    "date","month_id","nama_barang","supplier","subdept",
    "kel_barang","sub_kel","qty","hrg_beli","subtotal"
]

HIERARCHY = ["subdept", "kel_barang", "sub_kel", "supplier", "nama_barang"]
LEVEL_LABEL = {
    "subdept": "Subdept",
    "kel_barang": "Kel Barang",
    "sub_kel": "Sub Kel",
    "supplier": "Supplier",
    "nama_barang": "Product / Item",
}

# ============================================================
# STYLE
# ============================================================
st.markdown(
    """
    <style>
    .block-container {padding-top: 1.2rem; padding-bottom: 2rem;}
    div[data-testid="stMetric"] {
        border: 1px solid rgba(128,128,128,.25);
        border-radius: 10px;
        padding: 12px;
    }
    .small-note {
        font-size: 0.84rem;
        color: #666;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ============================================================
# FORMAT DISPLAY: RUPIAH / ACCOUNTING
# ============================================================
def format_rupiah(value):
    """Format Rupiah ala Indonesia: Rp. 1.234.567 tanpa desimal."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "Rp. 0"
    try:
        value = float(value)
    except (TypeError, ValueError):
        return value

    sign = "-" if value < 0 else ""
    angka = f"{abs(value):,.0f}".replace(",", ".")
    return f"{sign}Rp. {angka}"


MONEY_COLUMNS = {
    "revenue", "nilai_beli", "subtotal",
    "hrg_jual", "hrg_beli", "total_revenue"
}


def format_accounting_display(df):
    """Copy DataFrame untuk DISPLAY saja; data kalkulasi tetap numeric."""
    if not isinstance(df, pd.DataFrame):
        return df

    out = df.copy()
    for col in MONEY_COLUMNS.intersection(out.columns):
        out[col] = out[col].apply(format_rupiah)
    return out


# Semua st.dataframe otomatis menampilkan kolom monetary sebagai Rupiah.
# Data source tidak berubah, hanya layer display yang diformat.
_streamlit_dataframe_original = st.dataframe

def _dataframe_with_rupiah(data=None, *args, **kwargs):
    if isinstance(data, pd.DataFrame):
        data = format_accounting_display(data)

        # Jika ada NumberColumn config untuk kolom uang, hapus agar string
        # Rupiah hasil format tidak dipaksa kembali menjadi numeric.
        cc = kwargs.get("column_config")
        if isinstance(cc, dict):
            cc = dict(cc)
            for col in MONEY_COLUMNS:
                cc.pop(col, None)
            kwargs["column_config"] = cc

    return _streamlit_dataframe_original(data, *args, **kwargs)

st.dataframe = _dataframe_with_rupiah

# ============================================================
# HELPERS: DATA
# ============================================================
def clean_text_series(s):
    return (
        s.fillna("TIDAK TERKLASIFIKASI")
         .astype(str)
         .str.strip()
    )

def normalize_item_key(s):
    return (
        s.fillna("")
         .astype(str)
         .str.strip()
         .str.upper()
         .str.replace(r"\s+", " ", regex=True)
    )

@st.cache_data(show_spinner=False)
def load_csv(uploaded_file):
    return pd.read_csv(uploaded_file)

@st.cache_data(show_spinner=False)
def load_local_csv(path_str):
    return pd.read_csv(path_str)

def validate_columns(df, required):
    missing = [c for c in required if c not in df.columns]
    return missing

def prepare_data(df_jual, df_beli):
    jual = df_jual.copy()
    beli = df_beli.copy()

    jual["date"] = pd.to_datetime(jual["date"], errors="coerce")
    beli["date"] = pd.to_datetime(beli["date"], errors="coerce")

    for c in ["qty", "subtotal", "hrg_jual"]:
        jual[c] = pd.to_numeric(jual[c], errors="coerce").fillna(0)

    for c in ["qty", "subtotal", "hrg_beli"]:
        beli[c] = pd.to_numeric(beli[c], errors="coerce").fillna(0)

    for c in ["nama_barang","supplier","subdept","kel_barang","sub_kel"]:
        jual[c] = clean_text_series(jual[c])
        beli[c] = clean_text_series(beli[c])

    # key produk untuk matching jual vs beli
    jual["item_key"] = normalize_item_key(jual["nama_barang"])
    beli["item_key"] = normalize_item_key(beli["nama_barang"])

    jual["periode"] = jual["date"].dt.to_period("M").astype(str)
    beli["periode"] = beli["date"].dt.to_period("M").astype(str)

    jual["tahun"] = jual["date"].dt.year
    beli["tahun"] = beli["date"].dt.year

    jual["bulan"] = jual["date"].dt.month
    beli["bulan"] = beli["date"].dt.month

    return jual, beli

def apply_scope(df, scope):
    out = df
    for col, val in scope.items():
        if val is None:
            continue
        out = out[
            out[col].astype(str).str.casefold()
            == str(val).strip().casefold()
        ]
    return out

def restrict_months(jual, beli, months):
    if not months:
        return jual.iloc[0:0].copy(), beli.iloc[0:0].copy()
    return (
        jual[jual["periode"].isin(months)].copy(),
        beli[beli["periode"].isin(months)].copy()
    )

# ============================================================
# AGGREGATION
# ============================================================
def aggregate_level(jual, beli, level, scope=None, months=None):
    scope = scope or {}
    j = apply_scope(jual, scope)
    b = apply_scope(beli, scope)

    if months is not None:
        j, b = restrict_months(j, b, months)

    jg = (
        j.groupby([level, "periode"], as_index=False)
         .agg(
             qty_jual=("qty", "sum"),
             revenue=("subtotal", "sum")
         )
    )

    bg = (
        b.groupby([level, "periode"], as_index=False)
         .agg(
             qty_beli=("qty", "sum"),
             nilai_beli=("subtotal", "sum")
         )
    )

    x = pd.merge(
        jg, bg,
        on=[level, "periode"],
        how="outer"
    )

    for c in ["qty_jual","revenue","qty_beli","nilai_beli"]:
        x[c] = x[c].fillna(0)

    x["gap_qty"] = x["qty_beli"] - x["qty_jual"]
    x["ratio_beli_jual"] = np.where(
        x["qty_jual"] > 0,
        x["qty_beli"] / x["qty_jual"],
        np.nan
    )

    x = x.sort_values([level, "periode"]).reset_index(drop=True)

    x["growth_revenue_pct"] = (
        x.groupby(level)["revenue"].pct_change() * 100
    )
    x["growth_beli_pct"] = (
        x.groupby(level)["qty_beli"].pct_change() * 100
    )
    x["growth_jual_pct"] = (
        x.groupby(level)["qty_jual"].pct_change() * 100
    )

    # rank revenue per bulan: 1 = tertinggi
    x["rank_revenue"] = (
        x.groupby("periode")["revenue"]
         .rank(method="dense", ascending=False)
    )

    x["rank_bulan_lalu"] = (
        x.groupby(level)["rank_revenue"].shift(1)
    )
    # + berarti rank membaik, - berarti turun
    x["perubahan_rank"] = x["rank_bulan_lalu"] - x["rank_revenue"]

    return x



def aggregate_scope_total(jual, beli, scope=None, months=None):
    """Total pembelian, penjualan dan revenue per bulan untuk scope yang dipilih.

    Berbeda dengan aggregate_level(), fungsi ini TIDAK memecah data ke child category.
    Contoh scope={"subdept": "FASHION ANAK"} menghasilkan satu total FASHION ANAK per bulan.
    """
    scope = scope or {}
    j = apply_scope(jual, scope)
    b = apply_scope(beli, scope)

    if months is not None:
        j, b = restrict_months(j, b, months)

    jg = (
        j.groupby("periode", as_index=False)
         .agg(qty_jual=("qty", "sum"), revenue=("subtotal", "sum"))
    )
    bg = (
        b.groupby("periode", as_index=False)
         .agg(qty_beli=("qty", "sum"), nilai_beli=("subtotal", "sum"))
    )

    x = pd.merge(jg, bg, on="periode", how="outer")
    for c in ["qty_jual", "revenue", "qty_beli", "nilai_beli"]:
        x[c] = x[c].fillna(0)

    x = x.sort_values("periode").reset_index(drop=True)
    x["gap_qty"] = x["qty_beli"] - x["qty_jual"]
    x["ratio_beli_jual"] = np.where(
        x["qty_jual"] > 0,
        x["qty_beli"] / x["qty_jual"],
        np.nan
    )
    x["growth_revenue_pct"] = x["revenue"].pct_change() * 100
    x["growth_beli_pct"] = x["qty_beli"].pct_change() * 100
    x["growth_jual_pct"] = x["qty_jual"].pct_change() * 100
    return x


def scope_total_multibar_chart(total_monthly, title):
    """Satu scope = hanya 2 bar per bulan: TOTAL pembelian vs TOTAL penjualan."""
    if total_monthly.empty:
        return None

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=total_monthly["periode"],
            y=total_monthly["qty_beli"],
            name="Total Pembelian",
            hovertemplate="Bulan=%{x}<br>Total Qty Beli=%{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=total_monthly["periode"],
            y=total_monthly["qty_jual"],
            name="Total Penjualan",
            hovertemplate="Bulan=%{x}<br>Total Qty Jual=%{y:,.0f}<extra></extra>",
        )
    )
    fig.update_layout(
        title=title,
        barmode="group",
        xaxis_title="Bulan",
        yaxis_title="Qty Total",
        height=470,
        hovermode="x unified",
        legend_title="Total Flow",
        margin=dict(l=20, r=20, t=60, b=20),
    )
    return fig


def scope_total_revenue_chart(total_monthly, title):
    """Revenue total scope per bulan, tanpa breakdown child category."""
    if total_monthly.empty:
        return None

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=total_monthly["periode"],
            y=total_monthly["revenue"],
            name="Total Revenue",
            hovertemplate="Bulan=%{x}<br>Total Revenue=Rp. %{y:,.0f}<extra></extra>",
        )
    )
    fig.update_layout(
        title=title,
        xaxis_title="Bulan",
        yaxis_title="Revenue Total",
        yaxis=dict(
            title="Revenue Total",
            tickprefix="Rp. ",
            tickformat=",.0f",
        ),
        separators=",.",
        height=420,
        hovermode="x unified",
        margin=dict(l=20, r=20, t=60, b=20),
    )
    return fig


def scope_total_table(total_monthly):
    if total_monthly.empty:
        return total_monthly
    cols = [
        "periode", "revenue", "qty_jual", "qty_beli",
        "gap_qty", "ratio_beli_jual",
        "growth_revenue_pct", "growth_jual_pct", "growth_beli_pct"
    ]
    return total_monthly[cols].copy()

def summary_level(monthly, level):
    if monthly.empty:
        return pd.DataFrame()

    s = (
        monthly.groupby(level, as_index=False)
        .agg(
            qty_jual=("qty_jual","sum"),
            revenue=("revenue","sum"),
            qty_beli=("qty_beli","sum"),
            nilai_beli=("nilai_beli","sum"),
        )
    )

    s["gap_qty"] = s["qty_beli"] - s["qty_jual"]
    s["gap_abs"] = s["gap_qty"].abs()
    s["ratio_beli_jual"] = np.where(
        s["qty_jual"] > 0,
        s["qty_beli"] / s["qty_jual"],
        np.nan
    )

    total_rev = s["revenue"].sum()
    s["revenue_share"] = np.where(total_rev > 0, s["revenue"] / total_rev, 0)

    s = s.sort_values("revenue", ascending=False).reset_index(drop=True)
    s["rank_revenue"] = np.arange(1, len(s)+1)
    return s

def monthly_rank_table(monthly, level):
    if monthly.empty:
        return pd.DataFrame()

    t = monthly[
        [
            "periode", level, "revenue",
            "rank_revenue", "rank_bulan_lalu",
            "perubahan_rank", "growth_revenue_pct",
            "qty_jual","qty_beli","gap_qty","ratio_beli_jual"
        ]
    ].copy()

    return t.sort_values(["periode","rank_revenue"])

# ============================================================
# PARETO
# ============================================================
def pareto_child(jual, child_level, scope=None, months=None):
    scope = scope or {}
    j = apply_scope(jual, scope)
    if months is not None:
        j = j[j["periode"].isin(months)]

    p = (
        j.groupby(child_level, as_index=False)
         .agg(
             revenue=("subtotal","sum"),
             qty_jual=("qty","sum")
         )
    )

    p = p[p["revenue"] > 0].copy()
    p = p.sort_values("revenue", ascending=False).reset_index(drop=True)

    if p.empty:
        return p

    total = p["revenue"].sum()
    p["revenue_share"] = p["revenue"] / total
    p["cum_revenue_share"] = p["revenue_share"].cumsum()
    p["rank"] = np.arange(1, len(p)+1)
    p["supplier_or_item_pct"] = p["rank"] / len(p)

    cum_before = p["cum_revenue_share"] - p["revenue_share"]
    p["masuk_80pct_revenue"] = cum_before < 0.80

    n20 = max(1, math.ceil(len(p) * 0.20))
    p["masuk_top20pct_item"] = p["rank"] <= n20

    return p

def pareto_summary_one(p):
    if p.empty:
        return {
            "jumlah_item": 0,
            "jumlah_untuk_80": 0,
            "pct_item_untuk_80": np.nan,
            "share_top20pct": np.nan,
        }

    g80 = p[p["masuk_80pct_revenue"]]
    g20 = p[p["masuk_top20pct_item"]]

    return {
        "jumlah_item": len(p),
        "jumlah_untuk_80": len(g80),
        "pct_item_untuk_80": len(g80)/len(p),
        "share_top20pct": g20["revenue_share"].sum(),
    }

def pareto_supplier_by_subdept(jual, months=None):
    j = jual.copy()
    if months is not None:
        j = j[j["periode"].isin(months)]

    base = (
        j.groupby(["subdept","supplier"], as_index=False)
         .agg(revenue=("subtotal","sum"), qty_jual=("qty","sum"))
    )
    base = base[base["revenue"] > 0].copy()

    results = []
    details = []

    for subdept, g in base.groupby("subdept"):
        g = g.sort_values("revenue", ascending=False).reset_index(drop=True)
        total = g["revenue"].sum()
        g["revenue_share"] = g["revenue"] / total
        g["cum_revenue_share"] = g["revenue_share"].cumsum()
        g["rank"] = np.arange(1, len(g)+1)
        g["pct_supplier_kumulatif"] = g["rank"]/len(g)
        cum_before = g["cum_revenue_share"] - g["revenue_share"]
        g["masuk_80pct_revenue"] = cum_before < 0.80

        n20 = max(1, math.ceil(len(g)*0.20))
        g["masuk_top20pct_supplier"] = g["rank"] <= n20
        g["subdept"] = subdept
        details.append(g)

        g80 = g[g["masuk_80pct_revenue"]]
        g20 = g[g["masuk_top20pct_supplier"]]

        results.append({
            "subdept": subdept,
            "jumlah_supplier": len(g),
            "supplier_untuk_80pct_revenue": len(g80),
            "pct_supplier_untuk_80pct_revenue": len(g80)/len(g),
            "share_revenue_top20pct_supplier": g20["revenue_share"].sum(),
        })

    detail_df = pd.concat(details, ignore_index=True) if details else pd.DataFrame()
    summary_df = pd.DataFrame(results)

    if not summary_df.empty:
        summary_df["status_pareto"] = np.where(
            summary_df["share_revenue_top20pct_supplier"] >= 0.80,
            "80/20 kuat",
            "Revenue lebih tersebar"
        )
        summary_df = summary_df.sort_values(
            "share_revenue_top20pct_supplier",
            ascending=False
        )

    return summary_df, detail_df

# ============================================================
# ITEM EXCEPTION / OPPORTUNITY
# ============================================================
def item_flow_table(jual, beli, scope=None, months=None):
    scope = scope or {}

    j = apply_scope(jual, scope)
    b = apply_scope(beli, scope)

    if months is not None:
        j, b = restrict_months(j, b, months)

    # mapping hierarchy ikut item agar mudah dianalisis
    hierarchy_cols = ["subdept","kel_barang","sub_kel","supplier","item_key"]

    jg = (
        j.groupby(hierarchy_cols, as_index=False)
         .agg(
             nama_barang=("nama_barang","first"),
             qty_jual=("qty","sum"),
             revenue=("subtotal","sum")
         )
    )

    bg = (
        b.groupby(hierarchy_cols, as_index=False)
         .agg(
             nama_barang_beli=("nama_barang","first"),
             qty_beli=("qty","sum"),
             nilai_beli=("subtotal","sum")
         )
    )

    x = pd.merge(
        jg, bg,
        on=hierarchy_cols,
        how="outer"
    )

    for c in ["qty_jual","revenue","qty_beli","nilai_beli"]:
        x[c] = x[c].fillna(0)

    x["nama_barang"] = x["nama_barang"].fillna(x["nama_barang_beli"])
    x["gap_qty"] = x["qty_beli"] - x["qty_jual"]
    x["ratio_beli_jual"] = np.where(
        x["qty_jual"] > 0,
        x["qty_beli"]/x["qty_jual"],
        np.nan
    )

    total_rev = x["revenue"].sum()
    x["revenue_share"] = np.where(total_rev > 0, x["revenue"]/total_rev, 0)
    x["rank_revenue"] = x["revenue"].rank(method="dense", ascending=False)

    x["status"] = "Normal / Review"

    x.loc[
        (x["qty_beli"] > 0) & (x["qty_jual"] <= 0),
        "status"
    ] = "Dibeli tetapi tidak terjual"

    x.loc[
        (x["qty_jual"] > 0) & (x["qty_beli"] <= 0),
        "status"
    ] = "Ada penjualan tetapi tidak ada pembelian"

    x.loc[
        (x["qty_beli"] > 0)
        & (x["qty_jual"] > 0)
        & (x["ratio_beli_jual"] >= 2.0),
        "status"
    ] = "Pembelian jauh > penjualan"

    # Revenue booster: top 20% revenue item dengan pembelian relatif rendah
    if len(x) > 0:
        cutoff_rank = max(1, math.ceil(len(x)*0.20))
        booster = (
            (x["rank_revenue"] <= cutoff_rank)
            & (x["qty_jual"] > 0)
            & ((x["qty_beli"] <= 0) | (x["ratio_beli_jual"] < 0.70))
        )
        x.loc[booster, "status"] = "Revenue booster - cek replenishment"

    return x.sort_values("revenue", ascending=False).reset_index(drop=True)

# ============================================================
# VISUAL
# ============================================================
def multibar_chart(monthly, level, selected_items, title):
    if monthly.empty or not selected_items:
        return None

    df = monthly[monthly[level].isin(selected_items)].copy()
    if df.empty:
        return None

    fig = go.Figure()

    for item in selected_items:
        t = df[df[level] == item].sort_values("periode")
        if t.empty:
            continue

        fig.add_trace(
            go.Bar(
                x=t["periode"],
                y=t["qty_beli"],
                name=f"Beli | {item}",
                hovertemplate=(
                    f"<b>{item}</b><br>"
                    "Bulan=%{x}<br>"
                    "Qty Beli=%{y:,.0f}<extra></extra>"
                ),
            )
        )

        fig.add_trace(
            go.Bar(
                x=t["periode"],
                y=t["qty_jual"],
                name=f"Jual | {item}",
                hovertemplate=(
                    f"<b>{item}</b><br>"
                    "Bulan=%{x}<br>"
                    "Qty Jual=%{y:,.0f}<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        title=title,
        barmode="group",
        xaxis_title="Bulan",
        yaxis_title="Qty",
        height=520,
        legend_title="Flow",
        hovermode="x unified",
        margin=dict(l=20,r=20,t=60,b=20),
    )
    return fig

def revenue_chart(monthly, level, selected_items, title):
    df = monthly[monthly[level].isin(selected_items)].copy()
    if df.empty:
        return None

    fig = go.Figure()

    for item in selected_items:
        t = df[df[level] == item].sort_values("periode")
        fig.add_trace(
            go.Bar(
                x=t["periode"],
                y=t["revenue"],
                name=str(item),
                hovertemplate=(
                    f"<b>{item}</b><br>"
                    "Bulan=%{x}<br>"
                    "Revenue=Rp. %{y:,.0f}<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        title=title,
        barmode="group",
        xaxis_title="Bulan",
        yaxis=dict(
            title="Revenue",
            tickprefix="Rp. ",
            tickformat=",.0f",
        ),
        separators=",.",
        height=460,
        hovermode="x unified",
    )
    return fig

def pareto_chart(p, level, title):
    if p.empty:
        return None

    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            x=p[level],
            y=p["revenue"],
            name="Revenue",
            yaxis="y",
        )
    )

    fig.add_trace(
        go.Scatter(
            x=p[level],
            y=p["cum_revenue_share"]*100,
            name="Cumulative Revenue %",
            mode="lines+markers",
            yaxis="y2",
        )
    )

    # Garis target 80% dibuat pada secondary y-axis di bawah.
    fig.update_layout(
        title=title,
        xaxis=dict(tickangle=-45),
        yaxis=dict(
            title="Revenue",
            tickprefix="Rp. ",
            tickformat=",.0f",
        ),
        separators=",.",
        yaxis2=dict(
            title="Cumulative %",
            overlaying="y",
            side="right",
            range=[0,105],
            ticksuffix="%"
        ),
        height=560,
        margin=dict(l=20,r=20,t=60,b=150),
    )

    # manual 80% line on y2
    fig.add_shape(
        type="line",
        x0=0, x1=1,
        xref="paper",
        y0=80, y1=80,
        yref="y2",
        line=dict(dash="dash"),
    )

    return fig

# ============================================================
# EXCEL MONTHLY REPORT
# ============================================================
def make_excel_report(
    selected_month,
    jual,
    beli,
    top_subdept,
    rank_subdept,
    anomalies,
    pareto_summary
):
    output = BytesIO()

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        top_subdept.to_excel(
            writer,
            sheet_name="Top Subdept",
            index=False
        )

        rank_subdept.to_excel(
            writer,
            sheet_name="Monthly Rank",
            index=False
        )

        anomalies.to_excel(
            writer,
            sheet_name="Item Exception",
            index=False
        )

        pareto_summary.to_excel(
            writer,
            sheet_name="Pareto Supplier",
            index=False
        )

        # detail transaksi optional untuk bulan yang dipilih
        jual[jual["periode"] == selected_month].to_excel(
            writer,
            sheet_name="Raw Sales",
            index=False
        )

        beli[beli["periode"] == selected_month].to_excel(
            writer,
            sheet_name="Raw Purchase",
            index=False
        )

        # Format kolom uang pada Excel sebagai accounting Rupiah.
        rupiah_fmt = '"Rp." #,##0;[Red]-"Rp." #,##0'
        money_headers = {
            "revenue", "nilai_beli", "subtotal", "hrg_jual", "hrg_beli"
        }

        for ws in writer.book.worksheets:
            header_map = {
                cell.value: cell.column
                for cell in ws[1]
                if cell.value is not None
            }
            for header in money_headers:
                col_idx = header_map.get(header)
                if not col_idx:
                    continue
                for row_idx in range(2, ws.max_row + 1):
                    ws.cell(row=row_idx, column=col_idx).number_format = rupiah_fmt

    output.seek(0)
    return output

# ============================================================
# SIDEBAR IMPORT
# ============================================================
st.sidebar.title("📥 Data & Filter")

uploaded_jual = st.sidebar.file_uploader(
    "Import CSV Penjualan",
    type=["csv"],
    key="upload_jual"
)

uploaded_beli = st.sidebar.file_uploader(
    "Import CSV Pembelian",
    type=["csv"],
    key="upload_beli"
)

# fallback file local jika diletakkan satu folder dengan app
local_jual_candidates = [
    Path("data_penjualan_IDK_2026.csv"),
    Path("data/data_penjualan_IDK_2026.csv"),
]
local_beli_candidates = [
    Path("data_pembelian_IDK_2026.csv"),
    Path("data/data_pembelian_IDK_2026.csv"),
]

df_jual = None
df_beli = None

if uploaded_jual is not None:
    df_jual = load_csv(uploaded_jual)
else:
    for p in local_jual_candidates:
        if p.exists():
            df_jual = load_local_csv(str(p))
            break

if uploaded_beli is not None:
    df_beli = load_csv(uploaded_beli)
else:
    for p in local_beli_candidates:
        if p.exists():
            df_beli = load_local_csv(str(p))
            break

if df_jual is None or df_beli is None:
    st.title("IDK Revenue & Purchase Analytics")
    st.info(
        "Import **CSV Penjualan** dan **CSV Pembelian** dari sidebar. "
        "Format kolom harus sama dengan template yang disediakan."
    )

    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Format Penjualan")
        st.code(",".join(SALES_REQUIRED))

    with c2:
        st.subheader("Format Pembelian")
        st.code(",".join(PURCHASE_REQUIRED))

    st.stop()

missing_j = validate_columns(df_jual, SALES_REQUIRED)
missing_b = validate_columns(df_beli, PURCHASE_REQUIRED)

if missing_j or missing_b:
    st.error(
        f"Kolom belum sesuai.\n\n"
        f"Penjualan kurang: {missing_j}\n\n"
        f"Pembelian kurang: {missing_b}"
    )
    st.stop()

jual, beli = prepare_data(df_jual, df_beli)

all_months = sorted(
    set(jual["periode"].dropna().unique())
    | set(beli["periode"].dropna().unique())
)

selected_months = st.sidebar.multiselect(
    "Periode Analisis",
    options=all_months,
    default=all_months,
)

if not selected_months:
    st.warning("Pilih minimal satu bulan.")
    st.stop()

# threshold user editable
st.sidebar.markdown("---")
st.sidebar.subheader("Rule Screening")

ratio_high = st.sidebar.number_input(
    "Pembelian berlebih jika Beli/Jual ≥",
    min_value=1.0,
    value=2.0,
    step=0.1,
)

ratio_low = st.sidebar.number_input(
    "Replenishment rendah jika Beli/Jual <",
    min_value=0.0,
    value=0.70,
    step=0.05,
)

# ============================================================
# HEADER
# ============================================================
st.title("📊 IDK Revenue & Purchase Analytics")
st.caption(
    "Revenue-first dashboard | Purchase vs Sales | Drill-down | Pareto 80/20 | Monthly Rank"
)

jual_sel, beli_sel = restrict_months(jual, beli, selected_months)

total_revenue = jual_sel["subtotal"].sum()
total_qty_jual = jual_sel["qty"].sum()
total_qty_beli = beli_sel["qty"].sum()
n_supplier = jual_sel["supplier"].nunique()
n_product = jual_sel["item_key"].nunique()

m1,m2,m3,m4,m5 = st.columns(5)
m1.metric("Revenue", format_rupiah(total_revenue))
m2.metric("Qty Jual", f"{total_qty_jual:,.0f}")
m3.metric("Qty Beli", f"{total_qty_beli:,.0f}")
m4.metric("Supplier Aktif", f"{n_supplier:,}")
m5.metric("Product Terjual", f"{n_product:,}")

# ============================================================
# NAVIGATION
# ============================================================
tab_dashboard, tab_drill, tab_pareto, tab_exception, tab_monthly, tab_quality = st.tabs(
    [
        "🏠 Dashboard",
        "🔎 Drill-down",
        "📈 Pareto 80/20",
        "🚨 Opportunity & Exception",
        "🗓️ Monthly Report",
        "✅ Data Quality",
    ]
)

# ============================================================
# DASHBOARD
# ============================================================
with tab_dashboard:
    st.subheader("Top 10 Subdept Berdasarkan Revenue")
    st.caption(
        "Top 10 hanya untuk ranking. Grafik menampilkan TOTAL subdept yang dipilih per bulan, "
        "tanpa breakdown Kel Barang/Sub Kel/Supplier."
    )

    sub_monthly = aggregate_level(
        jual, beli,
        level="subdept",
        months=selected_months
    )
    sub_summary = summary_level(sub_monthly, "subdept")
    top10_sub = sub_summary.head(10).copy()

    show_cols = [
        "rank_revenue","subdept","revenue","revenue_share",
        "qty_jual","qty_beli","gap_qty","ratio_beli_jual"
    ]
    st.dataframe(
        top10_sub[show_cols],
        use_container_width=True,
        hide_index=True,
        column_config={
            "revenue_share": st.column_config.NumberColumn("Share Revenue", format="%.2f"),
        }
    )

    dashboard_subdept = st.selectbox(
        "Pilih Subdept untuk melihat TOTAL bulanan",
        top10_sub["subdept"].tolist(),
        index=0 if not top10_sub.empty else None,
        key="dashboard_subdept_total"
    )

    if dashboard_subdept:
        total_sub = aggregate_scope_total(
            jual, beli,
            scope={"subdept": dashboard_subdept},
            months=selected_months
        )

        c1, c2 = st.columns(2)
        with c1:
            fig = scope_total_revenue_chart(
                total_sub,
                f"Total Revenue Bulanan — {dashboard_subdept}"
            )
            if fig:
                st.plotly_chart(fig, use_container_width=True)

        with c2:
            fig = scope_total_multibar_chart(
                total_sub,
                f"Total Pembelian vs Penjualan — {dashboard_subdept}"
            )
            if fig:
                st.plotly_chart(fig, use_container_width=True)

        st.markdown("**Total bulanan subdept terpilih**")
        st.dataframe(
            scope_total_table(total_sub),
            use_container_width=True,
            hide_index=True,
        )

    st.subheader("Supplier & Product Tertinggi per Bulan")

    monthly_supplier = (
        jual_sel.groupby(["periode","supplier"], as_index=False)
        .agg(revenue=("subtotal","sum"), qty_jual=("qty","sum"))
    )
    monthly_supplier["rank"] = (
        monthly_supplier.groupby("periode")["revenue"]
        .rank(method="dense", ascending=False)
    )

    monthly_product = (
        jual_sel.groupby(["periode","nama_barang"], as_index=False)
        .agg(revenue=("subtotal","sum"), qty_jual=("qty","sum"))
    )
    monthly_product["rank"] = (
        monthly_product.groupby("periode")["revenue"]
        .rank(method="dense", ascending=False)
    )

    c1,c2 = st.columns(2)
    with c1:
        st.markdown("**Top Supplier setiap bulan**")
        st.dataframe(
            monthly_supplier[monthly_supplier["rank"] <= 10]
            .sort_values(["periode","rank"]),
            use_container_width=True,
            hide_index=True,
        )
    with c2:
        st.markdown("**Top Product setiap bulan**")
        st.dataframe(
            monthly_product[monthly_product["rank"] <= 10]
            .sort_values(["periode","rank"]),
            use_container_width=True,
            hide_index=True,
        )

# ============================================================
# DRILLDOWN
# ============================================================
with tab_drill:
    st.subheader("Revenue-first Hierarchical Drill-down")
    st.caption(
        "Rule revisi: grafik selalu menampilkan TOTAL kategori yang sedang dipilih per bulan. "
        "Child category hanya muncul di tabel Top 20 untuk dipilih ke drill-down berikutnya."
    )

    # ROOT: SUBDEPT
    root_monthly = aggregate_level(jual, beli, "subdept", months=selected_months)
    root_summary = summary_level(root_monthly, "subdept")
    top20_sub = root_summary.head(20)

    st.markdown("### Level 1 — Top 20 Subdept berdasarkan Revenue")
    st.dataframe(
        top20_sub[[
            "rank_revenue","subdept","revenue","revenue_share",
            "qty_jual","qty_beli","gap_qty","ratio_beli_jual"
        ]],
        use_container_width=True,
        hide_index=True,
    )

    selected_subdept = st.selectbox(
        "1️⃣ Pilih Subdept",
        top20_sub["subdept"].tolist(),
        index=0 if not top20_sub.empty else None,
    )

    if selected_subdept:
        scope_sub = {"subdept": selected_subdept}
        total_sub = aggregate_scope_total(jual, beli, scope_sub, selected_months)

        c1, c2 = st.columns(2)
        with c1:
            fig = scope_total_revenue_chart(
                total_sub,
                f"TOTAL Revenue — {selected_subdept}"
            )
            if fig:
                st.plotly_chart(fig, use_container_width=True)
        with c2:
            fig = scope_total_multibar_chart(
                total_sub,
                f"TOTAL Pembelian vs Penjualan — {selected_subdept}"
            )
            if fig:
                st.plotly_chart(fig, use_container_width=True)

        st.dataframe(scope_total_table(total_sub), use_container_width=True, hide_index=True)

        # CHILD: KEL BARANG
        kel_monthly = aggregate_level(
            jual, beli, "kel_barang", scope=scope_sub, months=selected_months
        )
        top20_kel = summary_level(kel_monthly, "kel_barang").head(20)

        st.markdown(f"### Level 2 — Top 20 Kel Barang di {selected_subdept}")
        st.dataframe(
            top20_kel[[
                "rank_revenue","kel_barang","revenue","revenue_share",
                "qty_jual","qty_beli","gap_qty","ratio_beli_jual"
            ]],
            use_container_width=True, hide_index=True
        )

        p_kel = pareto_child(
            jual, "kel_barang", scope=scope_sub, months=selected_months
        )
        ps = pareto_summary_one(p_kel)
        if ps["jumlah_item"]:
            st.info(
                f"Pareto Kel Barang: {ps['jumlah_untuk_80']} dari {ps['jumlah_item']} "
                f"({ps['pct_item_untuk_80']:.1%}) menghasilkan ±80% revenue {selected_subdept}. "
                f"Top 20% Kel Barang menyumbang {ps['share_top20pct']:.1%} revenue."
            )

        selected_kel = st.selectbox(
            "2️⃣ Pilih Kel Barang",
            top20_kel["kel_barang"].tolist(),
            index=0 if not top20_kel.empty else None,
        )

        if selected_kel:
            scope_kel = {"subdept": selected_subdept, "kel_barang": selected_kel}
            total_kel = aggregate_scope_total(jual, beli, scope_kel, selected_months)

            c1, c2 = st.columns(2)
            with c1:
                fig = scope_total_revenue_chart(
                    total_kel,
                    f"TOTAL Revenue — {selected_subdept} > {selected_kel}"
                )
                if fig:
                    st.plotly_chart(fig, use_container_width=True)
            with c2:
                fig = scope_total_multibar_chart(
                    total_kel,
                    f"TOTAL Pembelian vs Penjualan — {selected_kel}"
                )
                if fig:
                    st.plotly_chart(fig, use_container_width=True)

            st.dataframe(scope_total_table(total_kel), use_container_width=True, hide_index=True)

            # CHILD: SUB KEL
            subkel_monthly = aggregate_level(
                jual, beli, "sub_kel", scope=scope_kel, months=selected_months
            )
            top20_subkel = summary_level(subkel_monthly, "sub_kel").head(20)

            st.markdown(f"### Level 3 — Top 20 Sub Kel di {selected_kel}")
            st.dataframe(
                top20_subkel[[
                    "rank_revenue","sub_kel","revenue","revenue_share",
                    "qty_jual","qty_beli","gap_qty","ratio_beli_jual"
                ]],
                use_container_width=True, hide_index=True
            )

            p_subkel = pareto_child(
                jual, "sub_kel", scope=scope_kel, months=selected_months
            )
            ps = pareto_summary_one(p_subkel)
            if ps["jumlah_item"]:
                st.info(
                    f"Pareto Sub Kel: {ps['jumlah_untuk_80']} dari {ps['jumlah_item']} "
                    f"({ps['pct_item_untuk_80']:.1%}) menghasilkan ±80% revenue {selected_kel}. "
                    f"Top 20% Sub Kel menyumbang {ps['share_top20pct']:.1%} revenue."
                )

            selected_subkel = st.selectbox(
                "3️⃣ Pilih Sub Kel",
                top20_subkel["sub_kel"].tolist(),
                index=0 if not top20_subkel.empty else None,
            )

            if selected_subkel:
                scope_subkel = {
                    "subdept": selected_subdept,
                    "kel_barang": selected_kel,
                    "sub_kel": selected_subkel,
                }
                total_subkel = aggregate_scope_total(jual, beli, scope_subkel, selected_months)

                c1, c2 = st.columns(2)
                with c1:
                    fig = scope_total_revenue_chart(
                        total_subkel,
                        f"TOTAL Revenue — {selected_subkel}"
                    )
                    if fig:
                        st.plotly_chart(fig, use_container_width=True)
                with c2:
                    fig = scope_total_multibar_chart(
                        total_subkel,
                        f"TOTAL Pembelian vs Penjualan — {selected_subkel}"
                    )
                    if fig:
                        st.plotly_chart(fig, use_container_width=True)

                st.dataframe(scope_total_table(total_subkel), use_container_width=True, hide_index=True)

                # CHILD: SUPPLIER
                supplier_monthly = aggregate_level(
                    jual, beli, "supplier", scope=scope_subkel, months=selected_months
                )
                top20_supplier = summary_level(supplier_monthly, "supplier").head(20)

                st.markdown(f"### Level 4 — Top 20 Supplier di {selected_subkel}")
                st.dataframe(
                    top20_supplier[[
                        "rank_revenue","supplier","revenue","revenue_share",
                        "qty_jual","qty_beli","gap_qty","ratio_beli_jual"
                    ]],
                    use_container_width=True, hide_index=True
                )

                p_supplier = pareto_child(
                    jual, "supplier", scope=scope_subkel, months=selected_months
                )
                ps = pareto_summary_one(p_supplier)
                if ps["jumlah_item"]:
                    st.info(
                        f"Pareto Supplier: {ps['jumlah_untuk_80']} dari {ps['jumlah_item']} "
                        f"({ps['pct_item_untuk_80']:.1%}) menghasilkan ±80% revenue {selected_subkel}. "
                        f"Top 20% Supplier menyumbang {ps['share_top20pct']:.1%} revenue."
                    )

                selected_supplier = st.selectbox(
                    "4️⃣ Pilih Supplier",
                    top20_supplier["supplier"].tolist(),
                    index=0 if not top20_supplier.empty else None,
                )

                if selected_supplier:
                    scope_supplier = {
                        **scope_subkel,
                        "supplier": selected_supplier
                    }
                    total_supplier = aggregate_scope_total(
                        jual, beli, scope_supplier, selected_months
                    )

                    c1, c2 = st.columns(2)
                    with c1:
                        fig = scope_total_revenue_chart(
                            total_supplier,
                            f"TOTAL Revenue — Supplier {selected_supplier}"
                        )
                        if fig:
                            st.plotly_chart(fig, use_container_width=True)
                    with c2:
                        fig = scope_total_multibar_chart(
                            total_supplier,
                            f"TOTAL Pembelian vs Penjualan — Supplier {selected_supplier}"
                        )
                        if fig:
                            st.plotly_chart(fig, use_container_width=True)

                    st.dataframe(
                        scope_total_table(total_supplier),
                        use_container_width=True, hide_index=True
                    )

                    # CHILD: PRODUCT
                    product_monthly = aggregate_level(
                        jual, beli, "nama_barang",
                        scope=scope_supplier,
                        months=selected_months
                    )
                    top20_product = summary_level(product_monthly, "nama_barang").head(20)

                    st.markdown(f"### Level 5 — Top 20 Product Supplier {selected_supplier}")
                    st.dataframe(
                        top20_product[[
                            "rank_revenue","nama_barang","revenue","revenue_share",
                            "qty_jual","qty_beli","gap_qty","ratio_beli_jual"
                        ]],
                        use_container_width=True, hide_index=True
                    )

                    st.markdown("### Rank Revenue Product per Bulan")
                    ranks = monthly_rank_table(product_monthly, "nama_barang")
                    st.dataframe(
                        ranks[ranks["rank_revenue"] <= 20],
                        use_container_width=True, hide_index=True
                    )

                    p_product = pareto_child(
                        jual, "nama_barang",
                        scope=scope_supplier,
                        months=selected_months
                    )
                    ps = pareto_summary_one(p_product)
                    if ps["jumlah_item"]:
                        st.success(
                            f"Pareto Product: {ps['jumlah_untuk_80']} dari {ps['jumlah_item']} product "
                            f"({ps['pct_item_untuk_80']:.1%}) menghasilkan ±80% revenue supplier {selected_supplier}. "
                            f"Top 20% product menyumbang {ps['share_top20pct']:.1%} revenue."
                        )

# ============================================================
# PARETO PAGE
# ============================================================
with tab_pareto:
    st.subheader("Pareto 20/80 Revenue")

    pareto_summary, pareto_detail = pareto_supplier_by_subdept(
        jual,
        months=selected_months
    )

    st.markdown("### Supplier Pareto untuk Setiap Subdept")
    st.dataframe(
        pareto_summary,
        use_container_width=True,
        hide_index=True,
    )

    pareto_sub_options = pareto_summary["subdept"].tolist() if not pareto_summary.empty else []

    selected_pareto_sub = st.selectbox(
        "Pilih Subdept untuk detail Pareto Supplier",
        pareto_sub_options,
        index=0 if pareto_sub_options else None,
        key="pareto_subdept"
    )

    if selected_pareto_sub:
        d = pareto_detail[
            pareto_detail["subdept"] == selected_pareto_sub
        ].copy()

        st.dataframe(
            d[
                [
                    "rank","supplier","revenue","revenue_share",
                    "cum_revenue_share","pct_supplier_kumulatif",
                    "masuk_80pct_revenue","masuk_top20pct_supplier"
                ]
            ].head(50),
            use_container_width=True,
            hide_index=True,
        )

        fig = pareto_chart(
            d.head(30).rename(columns={"supplier":"pareto_name"}),
            "pareto_name",
            f"Pareto Supplier — {selected_pareto_sub}"
        )
        if fig:
            st.plotly_chart(fig, use_container_width=True)

    st.markdown("### Pareto Fleksibel Antar Level")

    pareto_scope_level = st.selectbox(
        "Analisis Pareto next-level dari",
        ["Subdept → Kel Barang","Kel Barang → Sub Kel","Sub Kel → Supplier","Supplier → Product"],
    )

    if pareto_scope_level == "Subdept → Kel Barang":
        options = (
            jual_sel.groupby("subdept")["subtotal"].sum()
            .sort_values(ascending=False).head(20).index.tolist()
        )
        parent = st.selectbox("Pilih Subdept", options, key="p_sub")
        p = pareto_child(
            jual, "kel_barang",
            scope={"subdept": parent},
            months=selected_months
        )
        child = "kel_barang"

    elif pareto_scope_level == "Kel Barang → Sub Kel":
        sub_options = (
            jual_sel.groupby("subdept")["subtotal"].sum()
            .sort_values(ascending=False).head(20).index.tolist()
        )
        psb = st.selectbox("Subdept", sub_options, key="p2_sub")
        kel_options = (
            apply_scope(jual_sel, {"subdept":psb})
            .groupby("kel_barang")["subtotal"].sum()
            .sort_values(ascending=False).head(20).index.tolist()
        )
        parent = st.selectbox("Kel Barang", kel_options, key="p_kel")
        p = pareto_child(
            jual, "sub_kel",
            scope={"subdept":psb,"kel_barang":parent},
            months=selected_months
        )
        child = "sub_kel"

    elif pareto_scope_level == "Sub Kel → Supplier":
        sub_options = (
            jual_sel.groupby("subdept")["subtotal"].sum()
            .sort_values(ascending=False).head(20).index.tolist()
        )
        psb = st.selectbox("Subdept", sub_options, key="p3_sub")
        kel_options = (
            apply_scope(jual_sel, {"subdept":psb})
            .groupby("kel_barang")["subtotal"].sum()
            .sort_values(ascending=False).head(20).index.tolist()
        )
        pkel = st.selectbox("Kel Barang", kel_options, key="p3_kel")
        subkel_options = (
            apply_scope(jual_sel, {"subdept":psb,"kel_barang":pkel})
            .groupby("sub_kel")["subtotal"].sum()
            .sort_values(ascending=False).head(20).index.tolist()
        )
        parent = st.selectbox("Sub Kel", subkel_options, key="p_subkel")
        p = pareto_child(
            jual, "supplier",
            scope={"subdept":psb,"kel_barang":pkel,"sub_kel":parent},
            months=selected_months
        )
        child = "supplier"

    else:
        sub_options = (
            jual_sel.groupby("subdept")["subtotal"].sum()
            .sort_values(ascending=False).head(20).index.tolist()
        )
        psb = st.selectbox("Subdept", sub_options, key="p4_sub")
        supplier_options = (
            apply_scope(jual_sel, {"subdept":psb})
            .groupby("supplier")["subtotal"].sum()
            .sort_values(ascending=False).head(20).index.tolist()
        )
        parent = st.selectbox("Supplier", supplier_options, key="p_supplier")
        p = pareto_child(
            jual, "nama_barang",
            scope={"subdept":psb,"supplier":parent},
            months=selected_months
        )
        child = "nama_barang"

    if not p.empty:
        ps = pareto_summary_one(p)
        c1,c2,c3 = st.columns(3)
        c1.metric("Jumlah Item", ps["jumlah_item"])
        c2.metric(
            "Item untuk 80% Revenue",
            f"{ps['jumlah_untuk_80']} ({ps['pct_item_untuk_80']:.1%})"
        )
        c3.metric(
            "Revenue Top 20% Item",
            f"{ps['share_top20pct']:.1%}"
        )

        st.dataframe(
            p[
                [
                    "rank",child,"revenue","revenue_share",
                    "cum_revenue_share","masuk_80pct_revenue",
                    "masuk_top20pct_item"
                ]
            ].head(50),
            use_container_width=True,
            hide_index=True,
        )

        fig = pareto_chart(
            p.head(30),
            child,
            f"Pareto — {LEVEL_LABEL.get(child, child)}"
        )
        if fig:
            st.plotly_chart(fig, use_container_width=True)

# ============================================================
# EXCEPTION / OPPORTUNITY
# ============================================================
with tab_exception:
    st.subheader("Opportunity & Exception — Item Level")
    st.caption(
        "Screening untuk mencari item penyebab beban pembelian maupun peluang revenue. "
        "Ini bukan kesimpulan overstock final karena data stock akhir belum tersedia."
    )

    item_flow = item_flow_table(
        jual,beli,
        months=selected_months
    )

    # overwrite rule based on user thresholds
    item_flow.loc[
        (item_flow["qty_beli"] > 0)
        & (item_flow["qty_jual"] > 0)
        & (item_flow["ratio_beli_jual"] >= ratio_high),
        "status"
    ] = "Pembelian berlebih - review"

    item_flow.loc[
        (item_flow["qty_jual"] > 0)
        & (item_flow["ratio_beli_jual"].notna())
        & (item_flow["ratio_beli_jual"] < ratio_low)
        & (item_flow["rank_revenue"] <= max(1, math.ceil(len(item_flow)*0.20))),
        "status"
    ] = "Revenue booster - pembelian perlu dimaksimalkan"

    status_counts = item_flow["status"].value_counts()

    c1,c2,c3,c4 = st.columns(4)
    c1.metric(
        "Dibeli, Tidak Terjual",
        int(status_counts.get("Dibeli tetapi tidak terjual", 0))
    )
    c2.metric(
        "Jual, Tidak Ada Beli",
        int(status_counts.get("Ada penjualan tetapi tidak ada pembelian", 0))
    )
    c3.metric(
        "Pembelian Berlebih",
        int(status_counts.get("Pembelian berlebih - review", 0))
    )
    c4.metric(
        "Revenue Booster",
        int(status_counts.get("Revenue booster - pembelian perlu dimaksimalkan", 0))
    )

    selected_status = st.multiselect(
        "Filter Status",
        options=item_flow["status"].value_counts().index.tolist(),
        default=[
            s for s in [
                "Dibeli tetapi tidak terjual",
                "Ada penjualan tetapi tidak ada pembelian",
                "Pembelian berlebih - review",
                "Revenue booster - pembelian perlu dimaksimalkan",
            ]
            if s in item_flow["status"].unique()
        ]
    )

    exception_view = (
        item_flow[item_flow["status"].isin(selected_status)]
        if selected_status else item_flow
    )

    st.dataframe(
        exception_view[
            [
                "status","rank_revenue","subdept","kel_barang","sub_kel",
                "supplier","nama_barang","revenue","qty_jual","qty_beli",
                "gap_qty","ratio_beli_jual","nilai_beli"
            ]
        ].head(500),
        use_container_width=True,
        hide_index=True,
    )

    st.download_button(
        "Download Exception CSV",
        data=exception_view.to_csv(index=False).encode("utf-8-sig"),
        file_name="idk_item_exception.csv",
        mime="text/csv"
    )

# ============================================================
# MONTHLY REPORT
# ============================================================
with tab_monthly:
    st.subheader("Monthly Report")

    selected_month = st.selectbox(
        "Pilih Bulan Report",
        all_months,
        index=len(all_months)-1 if all_months else 0,
        key="monthly_report_month"
    )

    month_list = [selected_month]

    month_sub = aggregate_level(
        jual,beli,"subdept",months=month_list
    )
    month_sub_summary = summary_level(month_sub,"subdept").head(20)

    st.markdown("### Top 20 Subdept Bulan Ini")
    st.dataframe(
        month_sub_summary,
        use_container_width=True,
        hide_index=True,
    )

    st.markdown("### Rank vs Bulan Sebelumnya")

    # rank table built across all months so previous month exists
    rank_all = aggregate_level(
        jual,beli,"subdept",months=all_months
    )
    rank_table = monthly_rank_table(rank_all,"subdept")
    rank_current = rank_table[
        rank_table["periode"] == selected_month
    ].sort_values("rank_revenue").head(20)

    st.dataframe(
        rank_current,
        use_container_width=True,
        hide_index=True,
    )

    # supplier/product top month
    mj = jual[jual["periode"] == selected_month].copy()

    top_supplier_month = (
        mj.groupby("supplier",as_index=False)
        .agg(revenue=("subtotal","sum"),qty_jual=("qty","sum"))
        .sort_values("revenue",ascending=False)
        .head(20)
    )
    top_supplier_month["rank"] = np.arange(1,len(top_supplier_month)+1)

    top_product_month = (
        mj.groupby("nama_barang",as_index=False)
        .agg(revenue=("subtotal","sum"),qty_jual=("qty","sum"))
        .sort_values("revenue",ascending=False)
        .head(20)
    )
    top_product_month["rank"] = np.arange(1,len(top_product_month)+1)

    c1,c2 = st.columns(2)
    with c1:
        st.markdown("### Top 20 Supplier")
        st.dataframe(
            top_supplier_month,
            use_container_width=True,
            hide_index=True,
        )

    with c2:
        st.markdown("### Top 20 Product")
        st.dataframe(
            top_product_month,
            use_container_width=True,
            hide_index=True,
        )

    monthly_ex = item_flow_table(
        jual,beli,months=[selected_month]
    )

    monthly_pareto_summary, _ = pareto_supplier_by_subdept(
        jual,months=[selected_month]
    )

    excel_file = make_excel_report(
        selected_month,
        jual,beli,
        month_sub_summary,
        rank_current,
        monthly_ex,
        monthly_pareto_summary
    )

    st.download_button(
        "📥 Download Monthly Report Excel",
        data=excel_file,
        file_name=f"IDK_Monthly_Report_{selected_month}.xlsx",
        mime=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    )

# ============================================================
# DATA QUALITY
# ============================================================
with tab_quality:
    st.subheader("Data Quality & Import Format")

    q1,q2 = st.columns(2)

    with q1:
        st.markdown("### Penjualan")
        st.write("Rows:", len(df_jual))
        st.write("Tanggal kosong:", int(jual["date"].isna().sum()))
        st.write("Qty negatif:", int((jual["qty"] < 0).sum()))
        st.write("Revenue negatif:", int((jual["subtotal"] < 0).sum()))
        st.write("Subdept unik:", int(jual["subdept"].nunique()))
        st.write("Supplier unik:", int(jual["supplier"].nunique()))
        st.write("Product unik:", int(jual["item_key"].nunique()))

    with q2:
        st.markdown("### Pembelian")
        st.write("Rows:", len(df_beli))
        st.write("Tanggal kosong:", int(beli["date"].isna().sum()))
        st.write("Qty negatif:", int((beli["qty"] < 0).sum()))
        st.write("Nilai beli negatif:", int((beli["subtotal"] < 0).sum()))
        st.write("Subdept unik:", int(beli["subdept"].nunique()))
        st.write("Supplier unik:", int(beli["supplier"].nunique()))
        st.write("Product unik:", int(beli["item_key"].nunique()))

    st.markdown("### Format Import Wajib")

    st.code(
        "Penjualan:\n" + ",".join(SALES_REQUIRED)
        + "\n\nPembelian:\n" + ",".join(PURCHASE_REQUIRED)
    )

    sales_template = pd.DataFrame(columns=SALES_REQUIRED)
    purchase_template = pd.DataFrame(columns=PURCHASE_REQUIRED)

    c1,c2 = st.columns(2)

    with c1:
        st.download_button(
            "Download Template Penjualan CSV",
            sales_template.to_csv(index=False).encode("utf-8-sig"),
            "template_penjualan.csv",
            "text/csv"
        )

    with c2:
        st.download_button(
            "Download Template Pembelian CSV",
            purchase_template.to_csv(index=False).encode("utf-8-sig"),
            "template_pembelian.csv",
            "text/csv"
        )

    st.warning(
        "Catatan analitik: dashboard menampilkan indikator pembelian berlebih / "
        "replenishment rendah berdasarkan flow pembelian vs penjualan. "
        "Untuk menyatakan OVERSTOCK/UNDERSTOCK secara final, tambahkan data stock "
        "awal/akhir, mutasi, retur, adjustment, dan idealnya kode barang."
    )
