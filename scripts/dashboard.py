"""
不動産取引価格ダッシュボード
国土交通省 不動産情報ライブラリAPI のデータを可視化する Streamlit アプリ。

起動:
    streamlit run scripts/dashboard.py
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

# ─────────────────────────────────────────
# パス定義
# ─────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "trades.csv"
SAMPLE_DIR = ROOT / "data" / "sample"

# ─────────────────────────────────────────
# ページ設定
# ─────────────────────────────────────────
st.set_page_config(
    page_title="不動産取引価格ダッシュボード",
    page_icon="🏠",
    layout="wide",
)

# カスタムCSS: KPIカード左ボーダー、余白調整
st.markdown(
    """
    <style>
    [data-testid="stMetric"] {
        background: #ffffff;
        border-left: 3px solid #1a56db;
        border-radius: 6px;
        padding: 14px 18px;
        box-shadow: 0 1px 2px rgba(0,0,0,0.04);
    }
    [data-testid="stMetricLabel"] { color: #6b7280; font-size: 12px; }
    [data-testid="stMetricValue"] { color: #111827; font-weight: 700; }
    .source-badge {
        display: inline-block;
        padding: 6px 10px;
        border-radius: 6px;
        font-size: 11px;
        text-align: center;
        width: 100%;
    }
    .source-api    { background: #ecfdf5; color: #047857; }
    .source-sample { background: #eff6ff; color: #1e40af; }
    .source-error  { background: #fef2f2; color: #b91c1c; line-height: 1.4; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ─────────────────────────────────────────
# データ読み込み
# ─────────────────────────────────────────
def _data_signature() -> tuple[str, float, str]:
    """現在使用するCSVファイル（パス・更新時刻）と読込ステータスを返す。
    ステータスは 'api' / 'sample' / 'error:<メッセージ>' のいずれか。"""
    if DATA_FILE.exists():
        return str(DATA_FILE), DATA_FILE.stat().st_mtime, "api"

    csvs = sorted(SAMPLE_DIR.glob("*.csv"))
    if not csvs:
        return "", 0.0, "error:サンプルCSVが data/sample/ に見つかりません"
    if len(csvs) > 1:
        names = "、".join(c.name for c in csvs)
        return "", 0.0, f"error:サンプルCSVが複数あります → {names}"
    return str(csvs[0]), csvs[0].stat().st_mtime, "sample"


@st.cache_data(ttl=3600)
def load_data(signature: tuple[str, float, str]) -> tuple[pd.DataFrame, str]:
    """trades.csv 優先、なければ data/sample/ の単一CSVをフォールバック。
    引数 signature はキャッシュキー用（ファイル更新時に自動で再読込）。
    戻り値: (DataFrame, ステータス 'api' | 'sample' | 'error:...')"""
    path_str, _, status = signature
    if status.startswith("error:"):
        return pd.DataFrame(), status

    df = read_csv_auto_encoding(Path(path_str))
    df = clean_data(df)
    return df, status


def read_csv_auto_encoding(path: Path) -> pd.DataFrame:
    """utf-8-sig（fetch_data.py出力）と cp932（reinfolib手動DL）両対応で読み込む。"""
    for encoding in ("utf-8-sig", "cp932"):
        try:
            return pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"CSVのエンコーディングを判定できません: {path}")


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """型変換と計算列の追加。"""
    numeric_cols = [
        "取引価格（総額）",
        "坪単価",
        "面積（㎡）",
        "取引価格（㎡単価）",
        "最寄駅：距離（分）",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # 単価（万円/㎡）= 取引価格 ÷ 面積 ÷ 10000
    # 面積=0や欠損は NaN にしてゼロ除算/infを回避
    if "取引価格（総額）" in df.columns and "面積（㎡）" in df.columns:
        area = df["面積（㎡）"].where(df["面積（㎡）"] > 0)
        df["単価_万円_per_㎡"] = (df["取引価格（総額）"] / area / 10000).round(1)

    return df


# ─────────────────────────────────────────
# サイドバー
# ─────────────────────────────────────────
def render_sidebar(df: pd.DataFrame, source: str) -> pd.DataFrame:
    st.sidebar.title("🏠 ダッシュボード")
    st.sidebar.caption("不動産取引価格")
    st.sidebar.divider()

    # エラー時はフィルター類をスキップして、データソース欄にエラーだけ表示
    if source.startswith("error:"):
        st.sidebar.caption("データソース")
        st.sidebar.markdown(
            f'<div class="source-badge source-error">⚠ {source[len("error:"):]}</div>',
            unsafe_allow_html=True,
        )
        return df

    prefs = sorted(df["都道府県名"].dropna().unique())
    selected_prefs = st.sidebar.multiselect("都道府県", prefs, default=prefs)
    df = df[df["都道府県名"].isin(selected_prefs)]

    cities = sorted(df["市区町村名"].dropna().unique())
    selected_cities = st.sidebar.multiselect("市区町村", cities, default=cities)
    df = df[df["市区町村名"].isin(selected_cities)]

    types = sorted(df["種類"].dropna().unique())
    selected_types = st.sidebar.multiselect("物件種別", types, default=types)
    df = df[df["種類"].isin(selected_types)]

    periods = sorted(df["取引時期"].dropna().unique())
    selected_periods = st.sidebar.multiselect("取引時期", periods, default=periods)
    df = df[df["取引時期"].isin(selected_periods)]

    st.sidebar.divider()
    st.sidebar.caption("データソース")
    if source == "api":
        st.sidebar.markdown(
            '<div class="source-badge source-api">📡 API取得データ</div>',
            unsafe_allow_html=True,
        )
    elif source == "sample":
        st.sidebar.markdown(
            '<div class="source-badge source-sample">📄 サンプルデータ</div>',
            unsafe_allow_html=True,
        )
    elif source.startswith("error:"):
        st.sidebar.markdown(
            f'<div class="source-badge source-error">⚠ {source[len("error:"):]}</div>',
            unsafe_allow_html=True,
        )

    st.sidebar.caption(f"絞り込み件数: **{len(df):,}件**")
    return df


# ─────────────────────────────────────────
# メインビュー
# ─────────────────────────────────────────
def render_kpi(df: pd.DataFrame) -> None:
    col1, col2, col3 = st.columns(3)

    count = len(df)
    avg_price = df["取引価格（総額）"].mean() if count else 0
    median_unit = df["単価_万円_per_㎡"].median() if count else 0

    col1.metric("取引件数", f"{count:,} 件")
    col2.metric(
        "平均取引価格",
        f"{avg_price / 1e8:.1f} 億円" if count else "—",
    )
    col3.metric(
        "㎡単価（中央値）",
        f"{median_unit:.0f} 万円/㎡" if count else "—",
    )


def render_city_chart(df: pd.DataFrame) -> None:
    st.subheader("市区町村別 平均取引価格")

    if df.empty or "市区町村名" not in df.columns:
        st.info("データがありません。")
        return

    city_avg = (
        df.dropna(subset=["市区町村名", "取引価格（総額）"])
        .groupby("市区町村名", as_index=False)["取引価格（総額）"]
        .mean()
        .sort_values("取引価格（総額）", ascending=True)
    )

    if city_avg.empty:
        st.info("集計可能なデータがありません。")
        return

    # 件数が多い場合は上位20市区町村まで
    if len(city_avg) > 20:
        city_avg = city_avg.tail(20)

    city_avg["平均価格_億円"] = (city_avg["取引価格（総額）"] / 1e8).round(2)

    fig = px.bar(
        city_avg,
        x="平均価格_億円",
        y="市区町村名",
        orientation="h",
        text="平均価格_億円",
        color_discrete_sequence=["#1a56db"],
    )
    fig.update_traces(
        texttemplate="%{text} 億円",
        textposition="outside",
    )
    fig.update_layout(
        height=max(280, 32 * len(city_avg) + 100),
        margin=dict(l=0, r=40, t=10, b=0),
        xaxis_title="平均取引価格（億円）",
        yaxis_title="",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_xaxes(showgrid=True, gridcolor="#f3f4f6")
    st.plotly_chart(fig, use_container_width=True)


def render_table(df: pd.DataFrame) -> None:
    st.subheader("取引データ一覧")

    display_cols = [
        "種類",
        "市区町村名",
        "地区名",
        "最寄駅：名称",
        "最寄駅：距離（分）",
        "面積（㎡）",
        "建築年",
        "取引価格（総額）",
        "取引時期",
    ]
    display_cols = [c for c in display_cols if c in df.columns]

    st.dataframe(
        df[display_cols],
        use_container_width=True,
        hide_index=True,
        column_config={
            "取引価格（総額）": st.column_config.NumberColumn(
                "取引価格", format="¥%d"
            ),
            "面積（㎡）": st.column_config.NumberColumn("面積", format="%d㎡"),
            "最寄駅：距離（分）": st.column_config.NumberColumn(
                "駅距離", format="%d分"
            ),
        },
    )

    csv_bytes = df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label="⬇ CSVダウンロード",
        data=csv_bytes,
        file_name="trades_filtered.csv",
        mime="text/csv",
    )


# ─────────────────────────────────────────
# エントリポイント
# ─────────────────────────────────────────
def main() -> None:
    df_all, source = load_data(_data_signature())
    df = render_sidebar(df_all, source)

    st.title("🏠 不動産取引価格ダッシュボード")
    st.caption("国土交通省 不動産情報ライブラリ")

    if source.startswith("error:"):
        st.error(
            f"データを読み込めませんでした: {source[len('error:'):]}\n\n"
            "`data/sample/` にCSVを1つだけ配置するか、"
            "`python scripts/fetch_data.py ...` で `data/trades.csv` を生成してください。"
        )
        return

    if df.empty:
        st.warning("該当するデータがありません。サイドバーのフィルターを調整してください。")
        return

    render_kpi(df)
    st.divider()
    render_city_chart(df)
    st.divider()
    render_table(df)


if __name__ == "__main__":
    main()
