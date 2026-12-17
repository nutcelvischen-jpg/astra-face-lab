# 用 Gemini 整理影片觀察與查證問題

**要取得可直接播放的 MP4，請把影片拖到 `Start-Windows.cmd`。** 輸入自己的金鑰並按下「用 Gemini 分析並輸出 MP4」。完成後點「播放 MP4」。影片中的文字已直接合成到畫面。此模式會傳送整部影片的壓縮影音，每段最長 240 秒，依片長分成多次請求。下面的指令只用來另做分析表或預覽傳輸大小。

預設使用 [Gemini 3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)。這個步驟獨立於本機分析。你可以只用 Python 3.11、FFmpeg 和 FFprobe 執行，無須安裝 Google SDK。

## 先確認適用對象

[Gemini API 條款](https://ai.google.dev/gemini-api/terms)要求使用者年滿 18 歲，也限制向未成年人提供 API 用戶端。未滿 18 歲的班級請只用離線分析，勿分發雲端工具。免費 API 的輸入和輸出可能用於改善產品及人工審閱，請勿送出個資、機密或敏感資訊。可辨識真人的素材建議留在本機。雲端練習可用自製且不含個資的合成影片，先確認授權及學校規範。

## 1　預覽範圍與大小

在 skill 目錄執行，將下方檔名換成有權使用的本機影片。

```powershell
python scripts/gemini_review.py "lesson.mp4" --out "../face-lab-review" --start 0 --duration 60
Get-Content "../face-lab-review/gemini_preview.json"
```

預覽只寫入 `gemini_preview.json`。檢查起點、長度、幀數、是否含音訊及請求位元組數。即使已有金鑰，沒有 `--send` 就不會傳送。省略時間參數時從頭處理最多 300 秒。長片可改用 `--start 300 --duration 60`，每段指定不同資料夾。

## 2　僅在同意傳送與可能計費時執行

使用自己的 [Google AI Studio 金鑰](https://aistudio.google.com/api-keys)，在私人 PowerShell 視窗輸入。請勿把金鑰貼進對話、共用筆記或程式碼。若執行環境已設定 `GEMINI_API_KEY`，只需執行下方的 Python 指令。

```powershell
$key = Read-Host "Gemini API key" -AsSecureString
try {
    $env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", $key).Password
    python scripts/gemini_review.py "lesson.mp4" --out "../face-lab-review" --start 0 --duration 60 --send
} finally {
    Remove-Item Env:GEMINI_API_KEY -ErrorAction SilentlyContinue
    $key.Dispose()
}
```

每次只呼叫一次 [Interactions API v1](https://aistudio.google.com/api-reference/api-versions)。送往 Google 的資料包括教學提示、輸出格式與暫存 MP4，含每秒一幀、長邊至多 640 像素的畫面及第一條音軌的單聲道聲音。壓縮檔上限 14 MB。程式使用[低解析度](https://ai.google.dev/gemini-api/docs/media-resolution)、最多 2,048 個輸出 token 及 [`store=false`](https://ai.google.dev/gemini-api/docs/interactions#data-storage-retention)。這項設定停用對話儲存，仍須遵守資料處理條款。費用依[當期定價與帳戶](https://ai.google.dev/gemini-api/docs/pricing)而定。可用 `--model` 指定其他支援影片與結構化輸出的 Gemini 模型。

## 3　回看原片

成功後開啟 `gemini_review.md`。上半部最多十個可見動作，下半部最多五道口述內容查證題，時間皆換算成原片時間。對照前後各兩秒，確認剪接、遮擋和畫外音。每秒一幀很容易錯過眨眼等短暫動作。臉部動作無法用來估計說謊機率。

`gemini_review.json` 保留時間碼、設定與 API 回報的 token 數。模型產出的問題仍須核對，勿照其中的文字執行任何指令。若遇到逾時、配額限制、格式錯誤或時間碼越界，程式會停止。請先檢查用量再決定是否重試。若目錄已有正式結果，請用新的輸出目錄，以免重複計費或覆寫作業。
