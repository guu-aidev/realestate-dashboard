# 不動産取引価格ダッシュボード（Web API連携）

国土交通省「不動産情報ライブラリ」APIから不動産取引データを取得し、地域・物件種別・取引時期で絞り込んで分析できるStreamlitダッシュボードです。

> 📌 このツールはポートフォリオ作品です。類似ツールのご依頼は[ランサーズのプロフィール](https://www.lancers.jp/profile/hongu_works?ref=header_menu)からお願いします。

## デモ

### 概要・地域別分析
KPI3枚（取引件数・平均取引価格・㎡単価中央値）＋市区町村別の平均取引価格ランキング（横棒グラフ）

![ダッシュボード概要](docs/dashboard_hero.png)

### 取引データ一覧
全フィルター適用後の取引データをテーブル表示＋ワンクリックでCSVダウンロード

![データ一覧](docs/dashboard_table.png)

## 対象クライアント

- 不動産仲介業者（エリア相場・地域比較）
- 不動産投資家（投資対象エリアの絞り込み）
- 金融機関の融資担当者（担保評価の参考データ）
- 出店戦略を考える小売・飲食事業者

## 主な機能

| 機能 | 内容 |
|------|------|
| サイドバーフィルター | 都道府県・市区町村・物件種別・取引時期を複数選択で絞り込み |
| KPIサマリー | 取引件数・平均取引価格・㎡単価中央値を即時表示 |
| 市区町村別ランキング | 平均取引価格の横棒グラフ（上位20市区町村） |
| データ一覧 | 種類・地区・最寄駅・面積・建築年・取引価格を一覧表示 |
| CSVダウンロード | 絞り込み済みデータを `utf-8-sig` エンコードでExcel対応出力 |
| データソース自動切替 | API取得データとサンプルデータをファイル存在で自動判別 |

## 使い方

サンプルデータ（東京都2025年・10,610件）が同梱されているため、以下の2コマンドで即起動できます。

```powershell
pip install -r requirements.txt
streamlit run streamlit_app.py
```

→ `http://localhost:8501` でダッシュボードが開きます。

> 📡 **最新データを取得したい場合:** [開発者向け情報](#開発者向け情報) の「データ取得仕様」を参照してください。国土交通省APIから任意の都道府県・期間のデータを取得できます。

## データソース

[国土交通省 不動産情報ライブラリ](https://www.reinfolib.mlit.go.jp/) が公開している不動産取引価格情報API（XIT001）を使用しています。

- 出典: 国土交通省「不動産情報ライブラリ」
- 利用料: 無料（要申請）
- 商用利用: 可能

**サンプルデータについて**

`data/sample/sample_tokyo_2025.csv` は不動産情報ライブラリの地図画面から手動でダウンロードした実データです。APIキー未取得でも動作確認ができるよう同梱しています。

---

## 開発者向け情報

<details>
<summary>技術スタック / ディレクトリ構成 / アーキテクチャ / データ取得仕様</summary>

### 技術スタック

- **Python 3.10+**
- **Streamlit** — Webダッシュボードフレームワーク（`@st.cache_data` で読込キャッシュ、mtime連動で自動無効化）
- **pandas** — CSV読込・絞り込み・集計（`utf-8-sig` / `cp932` 自動判定）
- **plotly** — インタラクティブな横棒グラフ
- **requests + tenacity** — API呼び出し（指数バックオフで最大3回リトライ、401/403は即終了）
- **python-dotenv** — APIキーを `.env` で管理（`.gitignore` 済み）

### ディレクトリ構成

```
02_scraping/
├── README.md
├── requirements.txt           # 依存ライブラリ
├── .env.example               # APIキー設定テンプレート
├── streamlit_app.py           # Streamlitダッシュボード本体（Cloud自動検出対応）
├── .streamlit/
│   └── config.toml            # テーマ設定（primaryColor）
├── scripts/
│   └── fetch_data.py          # API取得CLI（要APIキー）
├── data/
│   ├── sample/                # 即起動用フォールバックCSV
│   │   └── sample_tokyo_2025.csv
│   └── trades.csv             # API取得データ（gitignore、実行時生成）
└── docs/                      # スクリーンショット・設計ドキュメント
```

### アーキテクチャ

```mermaid
graph LR
    API["🌐 不動産情報ライブラリ API\nXIT001"]
    Sample["📁 data/sample/\nsample_tokyo_2025.csv"]
    Trades["📄 data/trades.csv"]
    Dashboard["🖥️ Streamlit Dashboard\n(localhost:8501)"]

    API -->|"fetch_data.py\nrequests + tenacity"| Trades
    Sample -.->|"フォールバック"| Dashboard
    Trades -->|"優先読込"| Dashboard
    Dashboard -->|"pandas + plotly\n絞り込み・集計・可視化"| User["👤 ブラウザ"]
```

### データ取得仕様

`scripts/fetch_data.py` は国土交通省 不動産情報ライブラリAPI（XIT001）を四半期ごとに呼び出し、結果を `data/trades.csv`（UTF-8-SIG）に保存するCLIツールです。サンプルデータより新しい・広いデータを使いたい場合に手動実行します。

**1. APIキーの取得**

1. [不動産情報ライブラリAPI利用申請](https://www.reinfolib.mlit.go.jp/api/request/) から申請（無料・5営業日程度）
2. メールでAPIキーを受領
3. `.env.example` を `.env` にコピーしてキーを設定

```
REINFOLIB_API_KEY=受領したキー
```

**2. データ取得コマンド**

```powershell
python scripts/fetch_data.py --prefecture 東京都 --from 2024-1 --to 2025-4
# → data/trades.csv 生成（例: 東京都2024-2025年で約118,000件）
```

主要オプション:

| 引数 | 例 | 説明 |
|------|-----|------|
| `--prefecture` | `東京都` / `13` | 都道府県名 or コード |
| `--from` | `2024-1` | 開始時期 `YYYY-Q` |
| `--to` | `2025-4` | 終了時期 `YYYY-Q` |
| `--output` | `data/trades.csv` | 出力先（省略可） |

CSV生成後はダッシュボードのブラウザを再読み込みするだけで反映されます（mtime連動でキャッシュ自動無効化）。サイドバーのバッジが「📄 サンプルデータ」→「📡 API取得データ」に切り替わります。

レート制限対策として四半期間に1秒のスリープを挟みます。`tenacity` で指数バックオフリトライ（2秒→4秒→8秒、最大3回）、認証エラー（401/403）は即終了します。

</details>

