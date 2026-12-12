# BCIT Driving EEG Analysis

## Dataset 簡介

這個 dataset 記錄受試者在駕駛情境中的 EEG 與行為訊號。實驗會對車輛施加向左或向右的橫向擾動，受試者需要操作方向盤，將車輛修正回定義的行駛車道。

目前檢查的 `sub-01/ses-01` 資料包含：

- 64 個 EEG channels
- 4 個 EOG channels
- 2 個 mastoid channels
- 4 個駕駛相關訊號：車道位置、方向盤角度、車速與車速偏差
- 取樣率：2,048 Hz

完整 channel 清單與 `.set` event 統計請參閱 [`channel_and_task_mark_summary.md`](channel_and_task_mark_summary.md)。

## Reaction time 定義

Reaction time 定義為「擾動開始」到「駕駛完成車道位置修正」之間的時間：

```text
Reaction time = 4312 發生時間 − 1111 或 1121 發生時間
```

使用的 Status event 編號如下：

| Event | 說明 |
|---:|---|
| 1111 | 左向擾動開始 |
| 1121 | 右向擾動開始 |
| 4311 | 駕駛開始修正車道位置，僅供檢查，不參與 reaction-time 計算 |
| 4312 | 駕駛完成車道位置修正 |

每個 `1111` 或 `1121` 會配對到下一個尚未使用、且位於下一次擾動開始之前的 `4312`。如果沒有符合條件的 `4312`，該擾動會標記為 `unmatched`。

## EDF
選用FP2、O2、UVEOG、LVEOG、LN、ANG

## 安裝

建議使用 Python 3.11 以上版本：

```powershell
python -m pip install -r requirements.txt
```

## 畫出 EDF 裡每一個 event 的 reaction time

執行 [`plot_all_reaction_time_from_edf.py`](plot_all_reaction_time_from_edf.py)：

```powershell
python plot_all_reaction_time_from_edf.py "input.EDF" --output-dir results --max-reaction-time 20
```

程式只會實際載入 EDF 的 Status channel 資料，不會將所有 EEG channels 載入記憶體。

若 Status channel 使用其他名稱，可手動指定：

```powershell
python plot_all_reaction_time_from_edf.py "input.EDF" --status-channel "Trigger" --output-dir results
```

如需查看所有選項：

```powershell
python plot_all_reaction_time_from_edf.py --help
```

## 輸出

假設輸入檔案是 `subject01.EDF`，程式會輸出：

- `results/subject01_reaction_time.csv`：每個擾動 event 的配對結果與真實 reaction time。
- `results/subject01_status_events.csv`：從 Status channel 解出的完整 event 清單。
- `results/subject01_reaction_time.png`：reaction time 與實驗時間的關係圖。

圖的 X 軸是從 EDF 開始計算的實驗時間，Y 軸是 reaction time。預設顯示上限為 20 秒：

- 20 秒以內使用圓點表示。
- 超過 20 秒使用位於 20 秒線上的三角形表示；CSV 仍保留真實時間。
- 找不到對應 `4312` 的 event 使用紅色叉號表示，CSV 中標記為 `unmatched`。
