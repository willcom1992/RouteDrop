# 送迎方法自動生成ツール（Python）

Google Maps Platform（Geocoding / Distance Matrix）と OR-Tools（VRPTW）で、送迎ルートを自動生成します。

## 事前準備

- Google Maps Platform を有効化し、APIキーを作成
- 環境変数 `GOOGLE_MAPS_API_KEY` を設定（`.env` でも可）

`.env.example` を `.env` にコピーして編集してください。

## インストール

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -e .
```

## 使い方

```powershell
shuttle-plan --input samples/input.json --depart 17:00
```

### 実行例（Googleなし / オフライン）

`--no-google` を付けると Google API を呼びません（代わりに入力JSONへ `lat/lng` と `time_matrix` が必要です）。

```powershell
shuttle-plan --input samples/input_no_google.json --no-google
```

### 実行例（Googleあり）

事前に `GOOGLE_MAPS_API_KEY` を設定してください（`.env` でも可）。PowerShell で一時的に設定する例：

```powershell
$env:GOOGLE_MAPS_API_KEY="YOUR_API_KEY_HERE"
shuttle-plan --input samples/input.json --depart 17:00
```

### `shuttle-plan` が起動できない場合（代替実行）

コンソールスクリプト経由ではなく、モジュール実行でも動きます：

```powershell
python -m shuttle_planner.cli --input samples/input.json --depart 17:00
```

### コマンド貼り付け時の注意

`--input` にはファイルパスだけを渡してください（`[...](...)` のような Markdown リンクを貼ると PowerShell が別コマンドとして解釈して失敗します）。

- `--depart` は出発時刻（HH:MM）。入力JSONに `depart_time` があれば省略可。
- 住所入力の場合、初回はGeocoding/Distance Matrixを呼びます（TTLキャッシュあり）。

## 入力JSON（例）

`samples/input.json` を参照。

## 注意

- Geocoding 結果の恒久キャッシュは禁止のため、本ツールは TTL（期限付き）キャッシュのみ行います。
- 渋滞は考慮しません（Googleの通常所要時間）。

## トラブルシュート

### `Fatal error in launcher` / `No module named 'shuttle_planner'` が出る

プロジェクトフォルダを移動・リネームした後に、editable install が古いパスを指したままになることがあります。
次を実行して入れ直してください（それでも直らなければ `.venv` を作り直してください）。

```powershell
python -m pip install -e .
```

### `REQUEST_DENIED (This API is not activated...)` が出る

Google を使うモードでは、少なくとも以下の API を Google Cloud Console で有効化してください：

- Geocoding API
- Distance Matrix API

あわせて課金（Billing）と API キーの制限（許可するAPI/参照元/IP）も確認してください。
