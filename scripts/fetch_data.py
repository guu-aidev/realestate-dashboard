"""
不動産取引価格データ取得スクリプト

国土交通省 不動産情報ライブラリAPI (XIT001) から取引価格データを取得し、
data/trades.csv にUTF-8-SIG形式で保存する。

使い方:
    # .env に REINFOLIB_API_KEY=xxxxx を設定後
    python scripts/fetch_data.py --prefecture 東京都 --from 2024-1 --to 2025-4

APIキー申請: https://www.reinfolib.mlit.go.jp/api/request/
APIマニュアル: https://www.reinfolib.mlit.go.jp/help/apiManual/xit001/
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

# ─────────────────────────────────────────
# 定数
# ─────────────────────────────────────────
API_URL = "https://www.reinfolib.mlit.go.jp/ex-api/external/XIT001"
ROOT = Path(__file__).resolve().parent.parent
OUTPUT_FILE = ROOT / "data" / "trades.csv"

PREFECTURE_CODES: dict[str, str] = {
    "北海道": "01", "青森県": "02", "岩手県": "03", "宮城県": "04",
    "秋田県": "05", "山形県": "06", "福島県": "07", "茨城県": "08",
    "栃木県": "09", "群馬県": "10", "埼玉県": "11", "千葉県": "12",
    "東京都": "13", "神奈川県": "14", "新潟県": "15", "富山県": "16",
    "石川県": "17", "福井県": "18", "山梨県": "19", "長野県": "20",
    "岐阜県": "21", "静岡県": "22", "愛知県": "23", "三重県": "24",
    "滋賀県": "25", "京都府": "26", "大阪府": "27", "兵庫県": "28",
    "奈良県": "29", "和歌山県": "30", "鳥取県": "31", "島根県": "32",
    "岡山県": "33", "広島県": "34", "山口県": "35", "徳島県": "36",
    "香川県": "37", "愛媛県": "38", "高知県": "39", "福岡県": "40",
    "佐賀県": "41", "長崎県": "42", "熊本県": "43", "大分県": "44",
    "宮崎県": "45", "鹿児島県": "46", "沖縄県": "47",
}

# APIレスポンス（英語キー）→ 日本語カラム名
COLUMN_MAP: dict[str, str] = {
    "Type": "種類",
    "PriceCategory": "価格情報区分",
    "Region": "地域",
    "MunicipalityCode": "市区町村コード",
    "Prefecture": "都道府県名",
    "Municipality": "市区町村名",
    "DistrictName": "地区名",
    "TradePrice": "取引価格（総額）",
    "PricePerUnit": "坪単価",
    "FloorPlan": "間取り",
    "Area": "面積（㎡）",
    "UnitPrice": "取引価格（㎡単価）",
    "LandShape": "土地の形状",
    "Frontage": "間口",
    "TotalFloorArea": "延床面積（㎡）",
    "BuildingYear": "建築年",
    "Structure": "建物の構造",
    "Use": "用途",
    "Purpose": "今後の利用目的",
    "Direction": "前面道路：方位",
    "Classification": "前面道路：種類",
    "Breadth": "前面道路：幅員（ｍ）",
    "CityPlanning": "都市計画",
    "CoverageRatio": "建ぺい率（％）",
    "FloorAreaRatio": "容積率（％）",
    "Period": "取引時期",
    "Renovation": "改装",
    "Remarks": "取引の事情等",
}


# ─────────────────────────────────────────
# 補助関数
# ─────────────────────────────────────────
def load_api_key() -> str:
    """.env から APIキーを読み込む。未設定ならエラー終了。"""
    load_dotenv(ROOT / ".env")
    key = os.getenv("REINFOLIB_API_KEY")
    if not key or key == "your_api_key_here":
        sys.exit(
            "❌ APIキーが設定されていません。\n"
            "   1. .env.example を .env にコピー\n"
            "   2. REINFOLIB_API_KEY=xxxxx を実際のキーに置き換え"
        )
    return key


def parse_year_quarter(s: str) -> tuple[int, int]:
    """'2024-1' → (2024, 1)"""
    try:
        y, q = s.split("-")
        year, quarter = int(y), int(q)
        if quarter not in (1, 2, 3, 4):
            raise ValueError
        return year, quarter
    except ValueError:
        sys.exit(f"❌ 期間の形式が不正です: {s} (例: 2024-1)")


def quarter_range(start: tuple[int, int], end: tuple[int, int]) -> list[tuple[int, int]]:
    """(2024, 3) から (2025, 2) まで → [(2024,3),(2024,4),(2025,1),(2025,2)]"""
    sy, sq = start
    ey, eq = end
    if (sy, sq) > (ey, eq):
        sys.exit(f"❌ 開始({sy}-{sq})が終了({ey}-{eq})より後です")

    result = []
    y, q = sy, sq
    while (y, q) <= (ey, eq):
        result.append((y, q))
        q += 1
        if q > 4:
            q = 1
            y += 1
    return result


def resolve_prefecture(arg: str) -> tuple[str, str]:
    """都道府県名またはコード → (name, code)"""
    if arg in PREFECTURE_CODES:
        return arg, PREFECTURE_CODES[arg]
    if arg in PREFECTURE_CODES.values():
        name = next(k for k, v in PREFECTURE_CODES.items() if v == arg)
        return name, arg
    sys.exit(f"❌ 都道府県が認識できません: {arg}")


# ─────────────────────────────────────────
# API呼び出し
# ─────────────────────────────────────────
@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type(requests.RequestException),
    reraise=True,
)
def fetch_quarter(
    api_key: str, area_code: str, year: int, quarter: int
) -> list[dict]:
    """1四半期分のデータを取得。"""
    response = requests.get(
        API_URL,
        params={"year": year, "quarter": quarter, "area": area_code},
        headers={"Ocp-Apim-Subscription-Key": api_key},
        timeout=60,
    )
    # 認証系エラーはリトライしても無駄なので即終了
    if response.status_code in (401, 403):
        sys.exit(
            f"❌ 認証エラー (HTTP {response.status_code}): "
            "APIキーが正しいか .env を確認してください"
        )
    response.raise_for_status()
    payload = response.json()

    if payload.get("status") != "OK":
        raise requests.RequestException(
            f"APIエラー: {payload.get('status')} - {payload}"
        )
    return payload.get("data", [])


# ─────────────────────────────────────────
# メイン処理
# ─────────────────────────────────────────
def fetch_all(
    api_key: str, pref_name: str, pref_code: str, periods: list[tuple[int, int]]
) -> pd.DataFrame:
    all_records: list[dict] = []
    total = len(periods)

    print(f"📡 {pref_name}（コード: {pref_code}）の取引データを取得します")
    print(f"   期間: {periods[0][0]}-Q{periods[0][1]} 〜 {periods[-1][0]}-Q{periods[-1][1]} ({total}四半期)\n")

    for i, (year, quarter) in enumerate(periods, 1):
        try:
            records = fetch_quarter(api_key, pref_code, year, quarter)
            print(f"  [{i}/{total}] {year}-Q{quarter}: {len(records):,}件")
            all_records.extend(records)
        except requests.RequestException as e:
            print(f"  [{i}/{total}] {year}-Q{quarter}: ❌ 失敗 ({e})")
        if i < total:
            time.sleep(1)  # レート制限対策（最終リクエスト後はスキップ）

    if not all_records:
        sys.exit("❌ 取得データが0件でした。")

    df = pd.DataFrame(all_records)
    df = df.rename(columns=COLUMN_MAP)
    print(f"\n✅ 合計 {len(df):,} 件取得完了")
    return df


def save_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"💾 保存先: {path}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="不動産情報ライブラリAPIから取引価格データを取得",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--prefecture",
        required=True,
        help="都道府県名またはコード (例: 東京都 / 13)",
    )
    parser.add_argument(
        "--from",
        dest="from_",
        required=True,
        help="開始時期 YYYY-Q (例: 2024-1)",
    )
    parser.add_argument(
        "--to",
        required=True,
        help="終了時期 YYYY-Q (例: 2025-4)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT_FILE,
        help=f"出力CSVパス (default: {OUTPUT_FILE})",
    )
    args = parser.parse_args()

    # Windowsコンソール文字化け対策
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]

    api_key = load_api_key()
    pref_name, pref_code = resolve_prefecture(args.prefecture)
    periods = quarter_range(parse_year_quarter(args.from_), parse_year_quarter(args.to))

    df = fetch_all(api_key, pref_name, pref_code, periods)
    save_csv(df, args.output)


if __name__ == "__main__":
    main()
