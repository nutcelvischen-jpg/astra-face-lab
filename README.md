# ASTRA Face Lab　影片表情觀察與發言查證

用一段訪談練習觀察臉部動作、檢查模型的表情標籤，再找證據核對發言內容。適合大學課堂、媒體識讀與多模態 AI 實作。繁體中文報告可離線開啟。

**[下載學生版 ZIP](https://github.com/nutcelvischen-jpg/astra-face-lab/archive/refs/heads/main.zip)**　·　[查證教學](references/evidence.md)　·　[Gemini 操作](references/gemini.md)　·　[抽樣與分類方法](references/method.md)　·　[Skill 入口](SKILL.md)

**先試三題，免金鑰。** 解壓縮後雙擊 `assets/evidence.html`。依照同一張伺服器規格表判讀三句話，按「揭曉並比較」查看支持、矛盾、證據不足的差別。

| 使用方式 | 取得的結果 | 影片送往何處 |
| --- | --- | --- |
| **Start-Windows.cmd** | **含原音、臉部網格、中文分析和查證狀態的 MP4**，另附可編輯的查證表 | 按下 Gemini 分析才會將全片壓縮影音分段送給 Google，可能計費 |
| **載入查證修訂檔** | 將查證依據和來源編號印入新版 MP4 | 原片及修訂檔都在本機處理，免金鑰 |
| 本機分析 | 臉框、七種表情外觀標籤、互動時間軸、可匯出筆記的練習頁與 CSV | 留在本機，初次安裝下載套件與模型 |
| 本機分析加上 `--annotate` | 另產生有時間碼與原音的標註 MP4 | 留在本機 |
| Gemini 預覽 | 檢查指定範圍、幀數與傳輸大小 | 留在本機 |
| Gemini 3.5 Flash-Lite 加上 `--send` | 時間碼、可見動作與口述內容查證題 | 傳送所選時段的壓縮影音給 Google，可能計費 |

**表情無法推算說謊機率。** 類別百分比指的是已分類畫面中各標籤的占比。畫面中有人張嘴可能只是在發音。請勿以此判斷當事人的情緒、誠信或意圖。[表情研究回顧](https://pubmed.ncbi.nlm.nih.gov/31313636/) · [非語言線索與測謊研究回顧](https://doi.org/10.1146/annurev-psych-010418-103135)

## 把影片拖進去，直接輸出 MP4

1. 安裝 Python 3.11（含 Python Launcher、pip 與 Tk）。電腦已有 Python 3.11 時可直接進到下一步。Windows x64 的圖形介面可自動取得 FFmpeg，其他模式請先安裝 FFmpeg 與 FFprobe。
2. 解壓縮 ZIP。把一支影片拖到 **Start-Windows.cmd**，或雙擊後選檔。第一次需要連網安裝套件及下載約 3.6 MB 的臉部模型。Windows x64 缺少 FFmpeg 時，自動下載約 120 MB 的影音工具。
3. 在遮蔽欄位輸入自己的 [Gemini API 金鑰](https://aistudio.google.com/api-keys)。確認有權提供影片給 Google，再按下 **用 Gemini 分析並輸出 MP4**。將傳送全片的壓縮影像與聲音，可能計費。僅供符合條款的成年使用者。免費服務請勿傳送個資或敏感內容。
4. 完成後點 **播放 MP4**。新檔名為「原檔名_中文分析.mp4」，存放在原片旁。畫面包含臉部網格、繁中動作描述、發言摘要與原音波形，無須開啟瀏覽器或字幕。多人鏡頭可能追錯臉，表情及發言摘要仍需回看核對。

## 核對說法，再將判讀放進影片

Gemini 擷取主張、辨別提問或意見。Windows 版不會自動上網查證。沒有附來源的主張顯示「尚未查證」。有提供公開資料查證能力的 AI 助理使用本 skill 時，可請它協助找原始文件並核對。

1. 按 **開啟查證表**。先用「先隱藏判讀」獨立作答，或按「編輯這段」核對原音，補上網址、查閱日期、文件段落和判讀理由。
2. 將每筆來源標為支持、反駁或背景。只有足以否定同一件事的資料才能標為反駁。表格會自動整理成 **有證據支持、與證據矛盾、證據不足**。提問或意見列為不適用。
3. 按 **套用修訂**、**下載修訂檔**。把 JSON 拖到 `Start-Windows.cmd` 再選原片，或在原視窗按「載入查證修訂檔」。按 **在本機輸出查證版 MP4**，取得新影片與更新的查證表，保留前一版。詳細判準見[查證教學](references/evidence.md)。

查證表與修訂檔會保存發言摘要、時間碼、原片指紋和註記，請和影片一樣妥善保管。網頁編輯不會自動存檔。

Gemini 每段最多處理 240 秒，取樣每秒一張，長片會分段。電腦以 MediaPipe 逐幀估計一張臉的關鍵點，再用 FFmpeg 輸出 1920 × 900、24 fps。嘴部數值是內唇距除以嘴寬，眼高寬比是雙眼各自的上下眼瞼間距除以眼寬再平均。側傾角以兩眼外角連線偏離水平的程度估算。原音訊電平以 dBFS 表示。這些讀數不能用來判定說謊。若要全程離線分析，請使用下方本機指令。

```powershell
winget install --id Python.Python.3.11 -e
winget install --id Gyan.FFmpeg -e
```

安裝後重開終端機，確認 `py -3.11 --version`、`ffmpeg -version`、`ffprobe -version` 都能執行。Windows、macOS 或 Linux 也可以直接用 Python 執行下方腳本。

## 安裝為 AI skill

- 把整個專案資料夾改名為 `astra-face-lab`，依使用的工具放進 [Antigravity](https://codelabs.developers.google.com/getting-started-agy-ide) 的 `~/.gemini/config/skills/` 或 Codex 的 `~/.codex/skills/`。確認該資料夾下一層直接是 `SKILL.md`，再開新會話。
- 初次使用 Gemini 的同學建議直接按下方 [Python API 教學](references/gemini.md) 操作，不需要 Gemini CLI。Google 已[停止舊版 CLI 的個人 Google 登入](https://developers.google.com/gemini-code-assist/docs/deprecations/code-assist-individuals?hl=en)。仍有相容環境者可用 [CLI 安裝指令](https://geminicli.com/docs/cli/skills/) `gemini skills install https://github.com/nutcelvischen-jpg/astra-face-lab.git`，再用 `/skills list` 確認。
- 不使用代理也能直接執行腳本。主機上的 AI 助理可能會把對話和附件傳至雲端。若素材不得離開電腦，請只在本機執行腳本，勿把影音交給雲端助理。

試著這樣問，並附上自己影片的本機路徑。

> 請用 astra-face-lab 分析這支訪談。先分辨提問者與回答者，只統計回答者入鏡的片段。輸出可回看的表情分類、標註影片和三個查證問題。Gemini 只做預覽，不要送出。

## 本機模式，另產生互動報告和簡版影片

在解壓後的專案根目錄開啟 PowerShell，將影片路徑換成自己的檔案。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$video = "D:\class\interview.mp4"
.\.venv\Scripts\python.exe scripts/face_lab.py $video --out "../review-01" --annotate
```

若只看特定時段，複製並修改 [windows.example.json](references/windows.example.json)，再加上 `--windows "../windows.json"`，每次使用新的輸出資料夾。時段以原片秒數計算。選段外的畫面仍會出現在標註影片中，**分享前請留意全片內容**。macOS 或 Linux 使用 `python3.11 -m venv .venv`，再以 `.venv/bin/python` 代替上述執行檔。

- `dashboard.html` 可直接開啟。勾選「隱藏模型標籤」，按左右鍵逐張檢視，寫下觀察後匯出筆記。
- `report.md` 及 `samples.csv` 可交叉核對分類分母、未分類原因及時間點。完整數據在 `analysis.json`。
- `annotated.mp4` 只在加上 `--annotate` 時產生。後續也能用 `python scripts/annotate.py VIDEO --out OUTPUT_DIR` 補做。
- 進行小組練習時，先各自記下三個可見動作，再比較模型標籤。哪一個可能受發音或鏡頭角度影響？選一句可查證的話，附上獨立資料來源以及仍無法判斷的部分。

## 選用 Gemini

[Gemini 教學](references/gemini.md)包含金鑰與實際傳送方式。只做預覽不需金鑰或 Google SDK。以下指令預覽前 60 秒，**不會套用本機選段**。

```powershell
py -3.11 scripts/gemini_review.py $video --out "../preview-01" --duration 60
```

[Google 的 API 條款](https://ai.google.dev/gemini-api/terms)規定適用年齡與資料用途。雲端操作供符合規範的成年使用者使用，未成年班級請只用本機分析。免費服務請勿送出個資、機密或敏感資料。用經授權、無可識別個資的練習影片，自己保管金鑰。

## 驗證與來源

在已安裝套件的環境執行 `python -m unittest discover -s tests -v`。測試使用合成影片及模擬 API 回應，不會呼叫付費模型。模型及其授權連結列於[方法文件](references/method.md)。

此專案延續 [ASTRA Sports Forensics](https://github.com/nutcelvischen-jpg/astra-sports-forensics) 的時間碼、影片標註與互動報告工作方式。程式沒有綁定特定人物或特定影片，也未附新聞素材、API 金鑰或臉部樣本。
