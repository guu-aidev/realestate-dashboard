# 実装計画: 02_scraping — 不動産取引価格ダッシュボード

## Context
フリーランスポートフォリオ #2。**国土交通省「不動産情報ライブラリ」API** から不動産取引価格データを取得し、Streamlitでシンプルなダッシュボードを構築する。ポートフォリオ #1（Excel/CSV自動化）と同じディレクトリ構成・コーディングスタイルに揃える。

**設計原則: シンプル・ミニマル**。情報過多を避け、誰が見ても3秒で理解できる画面にする。

---

## データソース

**国土交通省 不動産情報ライブラリAPI**
- 公式: https://www.reinfolib.mlit.go.jp/
- API申請: https://www.reinfolib.mlit.go.jp/api/request/
- API操作説明: https://www.reinfolib.mlit.go.jp/help/apiManual/xit001/
- 認証: APIキー必要（無料・申請後5営業日で発行）
- 利用料: 無料、商用利用OK

**取得カラム（API・XIT001で29項目）の主要なもの:**
- 種類（宅地/中古マンション等）
- 都道府県名・市区町村名・地区名
- 取引価格（総額）・坪単価・面積（㎡）
- 建築年・建物の構造・用途
- 都市計画・建ぺい率・容積率
- 取引時期（年・四半期）

**注意:** APIには最寄駅情報（最寄駅：名称・距離）が含まれない。地図画面の手動ダウンロードCSVには含まれている（仕様の差異）。

**サンプルデータ（手動取得済み）:**
- `data/sample/sample_tokyo_2025.csv` (10,610件、東京都全域、2025年第1〜4四半期)
- 文字コード: CP932 / Shift-JIS（reinfolibのデフォルト出力）

---

## ファイル構成

```
02_scraping/
├── README.md                    (日本語ドキュメント)
├── requirements.txt
├── .env.example                 (APIキー設定テンプレート)
├── .gitignore
├── .streamlit/
│   └── config.toml              (テーマ設定: primaryColor)
├── scripts/
│   ├── fetch_data.py            APIフェッチ + CSV保存
│   └── dashboard.py             Streamlitダッシュボード
├── data/
│   ├── trades.csv               (実行時生成、APIから取得した最新データ)
│   └── sample/
│       └── sample_tokyo_2025.csv  (即起動用フォールバック)
└── docs/
    ├── implementation_plan.md
    ├── mockup.html              (UIモックアップHTML)
    ├── dashboard_mockup.png     (UIモックアップ画像)
    ├── dashboard_hero.png       (READMEヒーロー画像)
    └── dashboard_table.png      (READMEテーブル画像)
```

---

## requirements.txt

```
streamlit>=1.35.0
plotly>=5.22.0
pandas>=2.2.0
requests>=2.32.0
tenacity>=8.3.0
python-dotenv>=1.0.0
```

`python-dotenv` で APIキーを `.env` から読み込む（コミット禁止）。

---

## Script 1: `fetch_data.py`

**主要関数:**

| 関数 | 役割 |
|------|------|
| `load_api_key()` | `.env` から `REINFOLIB_API_KEY` を読み込み |
| `parse_year_quarter(s)` | `"2024-1"` → `(2024, 1)` |
| `quarter_range(start, end)` | 四半期範囲を展開 |
| `resolve_prefecture(arg)` | `"東京都"` または `"13"` を `(name, code)` に解決 |
| `fetch_quarter()` | tenacityでリトライ・401/403は即終了 |
| `fetch_all()` | 進捗表示付き四半期ループ |
| `save_csv()` | UTF-8-SIG でCSV出力（Excel対応） |

**APIエンドポイント:**
```
GET https://www.reinfolib.mlit.go.jp/ex-api/external/XIT001
?year=2025&quarter=1&area=13
Headers: Ocp-Apim-Subscription-Key: <APIキー>
```

**CLI例:**
```powershell
python scripts/fetch_data.py --prefecture 東京都 --from 2024-1 --to 2025-4
# → data/trades.csv 生成
```

---

## Script 2: `dashboard.py` (Streamlit)

**画面構成:**

```
┌────────────────────────────────────────────────────────┐
│ 🏠 不動産取引価格ダッシュボード                          │
│ 国土交通省 不動産情報ライブラリ                          │
├──────────┬─────────────────────────────────────────────┤
│ Sidebar  │  KPI 3枚: 取引件数 / 平均価格 / ㎡単価中央値 │
│          ├─────────────────────────────────────────────┤
│ 都道府県 │                                             │
│ 市区町村 │  市区町村別 平均取引価格（横棒グラフ）       │
│ 物件種別 │  ※APIに最寄駅情報がないため市区町村別に変更 │
│ 取引時期 ├─────────────────────────────────────────────┤
│          │  取引データ一覧（テーブル）                  │
│ データ   │  + CSVダウンロードボタン                     │
│ ソース   │                                             │
│ バッジ   │                                             │
└──────────┴─────────────────────────────────────────────┘
```

**`@st.cache_data(ttl=3600)` の `load_data()`:**
- `data/trades.csv` 優先 → なければ `data/sample/sample_tokyo_2025.csv` フォールバック
- 引数 `signature` にファイルパス + 更新時刻を渡し、ファイル差し替え時にキャッシュ自動無効化
- `単価_万円_per_㎡` の計算列を追加（面積=0時は NaN にしてゼロ除算回避）
- 文字コード: utf-8-sig と cp932 を自動判定

**サイドバー（全フィルター multiselect で統一）:**
- 都道府県 multiselect（デフォルト全選択）
- 市区町村 multiselect（前段の絞込結果から候補生成・カスケード）
- 物件種別 multiselect
- 取引時期 multiselect
- データソースバッジ（📡 API取得 / 📄 サンプルデータ）
- 絞り込み件数表示

**メインエリア:**

| セクション | 内容 |
|-----------|------|
| KPI 3枚 | 取引件数 / 平均取引価格（億円） / ㎡単価中央値（万円） |
| 棒グラフ | 市区町村別 平均取引価格（plotly horizontal bar、上位20件） |
| テーブル | st.dataframe（種類・市区町村・地区・最寄駅・面積・建築年・取引価格・取引時期） |
| ダウンロード | st.download_button で CSV (utf-8-sig) |

**カスタムCSS:** KPIカードに左ボーダーアクセント（#1a56db）
**Streamlitテーマ:** `.streamlit/config.toml` で primaryColor を warm gray-blue (#455a78) に設定

---

## 実装上の重要な判断

- **シンプル優先**: KPI 3枚・グラフ1本・テーブル1個。情報過多を避ける
- **日本語カラム名をそのまま保持**: 翻訳レイヤー不要、日本語データリテラシーをコードで示す
- **文字コード**: CSV出力は `utf-8-sig`（Windows Excel対応）。reinfolib手動DLは `cp932` → 両対応で読み込み
- **APIキー管理**: `.env` ファイル（`.gitignore` 必須）
- **APIキーなしでも動く**: サンプルCSVフォールバックでクライアントが即起動できる
- **棒グラフは市区町村別**: APIレスポンスに最寄駅情報がないため、API・サンプル両方で動く軸を選択
- **キャッシュ自動無効化**: ファイル更新時刻をキャッシュキーに含めることで `fetch_data.py` 後の再起動不要

---

## README構成（日本語）

1. タイトル + デモスクリーンショット（dashboard_hero.png + dashboard_table.png）
2. 対象クライアント（不動産仲介業者・投資家・金融機関・出店戦略担当）
3. 主な機能一覧（表形式）
4. 使い方
   - サンプルデータで即起動（APIキー不要）
   - 実APIで最新データ取得（APIキー申請手順含む）
5. アーキテクチャ図（mermaid）
6. 技術スタック
7. データ出典（国土交通省 不動産情報ライブラリ）
8. ライセンス（MIT）

---

## 実装手順（全完了）

| # | ステップ | 完了条件 | 状態 |
|---|--------|---------|------|
| 1 | requirements.txt + .gitignore + .env.example | 設定ファイル整備 | ✅ 完了 |
| 2 | dashboard.py 実装 | サンプルCSVで起動して全UI表示OK | ✅ 完了 |
| 3 | APIキー申請 | メールでキー受領 | ✅ 申請済（受領待ち） |
| 4 | fetch_data.py 実装 | コード完成（実動作確認はAPIキー到着後） | ✅ 完了 |
| 5 | dashboard.py を実データで再確認 | API取得バッジ表示・件数増加 | ⏳ APIキー到着後 |
| 6 | README.md + スクリーンショット | 第三者が3分で理解できる状態 | ✅ 完了 |

---

## APIキー到着後の確認項目

実装中はAPIキー未取得のまま進めているため、以下は到着後に必ず検証する。

| # | 確認内容 | 問題があった場合の対応 |
|---|---------|---------------------|
| 1 | `fetch_data.py` でデータ取得が成功するか | エンドポイントURL・パラメータ名を仕様書と再照合 |
| 2 | 取得件数が妥当か（東京都4四半期で数千〜数万件想定） | エリアコード・四半期指定を確認 |
| 3 | レスポンスJSONのカラム名が `COLUMN_MAP` と一致するか | 想定外のフィールドが来たら `COLUMN_MAP` を更新 |
| 4 | `status != "OK"` がどう発火するか実観測 | 必要なら専用例外 `ReinfolibAPIError` を導入（現状は `RequestException` を流用） |
| 5 | 認証エラー(401/403)時の即終了が機能するか | レスポンスヘッダー含めて確認 |
| 6 | 出力CSV（utf-8-sig）を dashboard が読めるか | エンコーディング判別 fallback の動作確認 |
| 7 | dashboard で「📡 API取得データ」バッジに切り替わるか | キャッシュ無効化（mtime連動）が機能しているか |
| 8 | APIに最寄駅情報がないことの最終確認 | **公式ドキュメント上は無し → 確定。市区町村別グラフで対応済** |

---

## 検証手順

```powershell
# 1. 依存インストール
pip install -r requirements.txt

# 2. サンプルデータでダッシュボード起動（APIキー不要）
streamlit run scripts/dashboard.py
# → localhost:8501 で4セクション表示
# → サイドバー「📄 サンプルデータ」バッジ表示

# 3. APIキー設定
# .env.example を .env にコピーし REINFOLIB_API_KEY=xxxxx を実際のキーに

# 4. 実データ取得
python scripts/fetch_data.py --prefecture 東京都 --from 2024-1 --to 2025-4
# → data/trades.csv 生成

# 5. 実データでダッシュボード再起動（または Rerun）
streamlit run scripts/dashboard.py
# → 「📡 API取得データ」バッジ表示

# 6. エッジケース
# - 単一フィルター → クラッシュしないこと
# - CSVダウンロード → Excelで文字化けしないこと
# - 面積=0行 → 単価がNaN扱いで集計に含まれないこと
```

---

## 対象ファイル

- `c:\workspace\freelance\portfolio\02_scraping\requirements.txt`
- `c:\workspace\freelance\portfolio\02_scraping\scripts\fetch_data.py`
- `c:\workspace\freelance\portfolio\02_scraping\scripts\dashboard.py`
- `c:\workspace\freelance\portfolio\02_scraping\.env.example`
- `c:\workspace\freelance\portfolio\02_scraping\.gitignore`
- `c:\workspace\freelance\portfolio\02_scraping\.streamlit\config.toml`
- `c:\workspace\freelance\portfolio\02_scraping\README.md`
