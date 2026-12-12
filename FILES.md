# 專案檔案說明

## 原始碼與文件

| 檔案 | 用途 | 輸入 | 輸出 |
|---|---|---|---|
| `plot_all_reaction_time_from_edf.py` | 讀取 EDF 的 Status channel，畫出 EDF 裡每一個擾動 event 的 reaction time。擾動開始為 `1111` 或 `1121`，駕駛開始反應為 `4311`。 | 一個包含 Status channel 的 `.EDF` 檔案，以及選用的命令列參數 | Reaction-time CSV、Status-events CSV、Reaction-time PNG |
| `README.md` | 簡介 dataset、reaction-time 定義、安裝方式與程式使用方法。 | 無 | Markdown 使用說明 |
| `FILES.md` | 說明專案中每一個檔案的用途、輸入與輸出。 | 無 | Markdown 檔案索引 |
| `channel_and_task_mark_summary.md` | 記錄已檢查 `.set` 檔案的 74 個 channels、task event 編號、event 次數及命名注意事項。 | `sub-01_ses-01_task-Drive_run-1_eeg.set`、`task-Drive_events.json` | Channel 與 event 摘要 |
| `requirements.txt` | 列出執行 EDF 分析程式所需的 Python 套件。 | 無 | Python 相依套件清單 |

