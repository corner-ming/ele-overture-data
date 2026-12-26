# Overture Maps 台灣餐飲資料自動預處理設定指南

這個專案已內建 **GitHub Actions + DuckDB** 每月免費自動化流程，可直接從 Overture Maps Foundation（S3 Parquet）遠端篩選出台灣餐飲點位，壓縮成輕量 `.jsonl.gz` 並發布到 GitHub Releases。

## 檔案位置
- Workflow：[overture_taiwan_places.yml](file:///C:/Users/yumin/.gemini/antigravity/scratch/ele-app/.github/workflows/overture_taiwan_places.yml)
- 查詢 SQL：[export_overture_taiwan.sql](file:///C:/Users/yumin/.gemini/antigravity/scratch/ele-app/scripts/export_overture_taiwan.sql)

## 啟用步驟（只需做一次）
1. 在 GitHub 建立一個公開（或私有）Repository，將此專案推送上去。
2. 進入 GitHub 專案的 **Settings → Actions → General → Workflow permissions**，確認已勾選 **Read and write permissions**。
3. 進入 **Actions** 分頁，點選 **Build Taiwan Overture Food Snapshot → Run workflow** 手動跑第一次測試（之後每個月 2 號台灣時間 11:00 會自動更新）。
4. 執行完成後，GitHub Releases 會出現兩個固定下載網址：
   - 清單中繼檔：`https://github.com/<你的帳號>/<倉庫名>/releases/latest/download/manifest.json`
   - 壓縮資料檔：`https://github.com/<你的帳號>/<倉庫名>/releases/latest/download/overture_taiwan_food.jsonl.gz`

## 輸出欄位格式（JSON Lines）
每一行代表一間台灣餐飲／咖啡／甜點／飲料店家：
```json
{"id":"...","name":"某某拉麵","category":"ramen_restaurant","taxonomy":"eat_and_drink","lat":25.0339,"lng":121.5645,"confidence":0.92,"address":"...","city":"Taipei","phone":"...","website":"..."}
```

## 本機手動測試（選用）
若你想在電腦直接測試 DuckDB 查詢：
```powershell
duckdb -c "SET VARIABLE latest_release = '2026-12-16.0';" -f scripts/export_overture_taiwan.sql
```
（可先用 `curl https://stac.overturemaps.org/catalog.json` 查看最新 `latest` 版本號。）

## 下一步：串接至《餓了》App
等第一次 GitHub Release 跑出來拿到固定下載網址後，只要貼給我，我就幫你在 App 裡加上 `OvertureSnapshotClient`：
- 背景檢查 `manifest.json` 有新版才下載 `.jsonl.gz` 快取到手機私有空間；
- 搜尋附近店家時即時合併 Overture + Google Places + OSM 並去重；
- 離線也能查到超齊全的台灣在地餐飲點位（0 Google API 額度消耗）。
