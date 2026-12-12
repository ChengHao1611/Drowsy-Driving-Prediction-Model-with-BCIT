# sub-01 ses-01 Drive EEG 資料摘要

## 資料來源

- 資料夾：`E:\專題\BCIT\data\sub-01\ses-01`
- EEGLAB 檔案：`eeg\sub-01_ses-01_task-Drive_run-1_eeg.set`
- Event 定義：`E:\專題\BCIT\task-Drive_events.json`
- 記錄日期：2026-12-01

## `.set` 檔案概要

| 項目 | 數值 |
|---|---:|
| Channel 數量 | 74 |
| 資料點數（每個 channel） | 2,054,144 |
| Trials | 1 |
| 取樣率 | 2,048 Hz |
| Event 總數 | 292 |

## Channels

### EEG channels（64）

1. Fp1
2. AF7
3. AF3
4. F1
5. F3
6. F5
7. F7
8. FT7
9. FC5
10. FC3
11. FC1
12. C1
13. C3
14. C5
15. T7
16. TP7
17. CP5
18. CP3
19. CP1
20. P1
21. P3
22. P5
23. P7
24. P9
25. PO7
26. PO3
27. O1
28. Iz
29. Oz
30. POz
31. Pz
32. CPz
33. Fpz
34. Fp2
35. AF8
36. AF4
37. AFz
38. Fz
39. F2
40. F4
41. F6
42. F8
43. FT8
44. FC6
45. FC4
46. FC2
47. FCz
48. Cz
49. C2
50. C4
51. C6
52. T8
53. TP8
54. CP6
55. CP4
56. CP2
57. P2
58. P4
59. P6
60. P8
61. P10
62. PO8
63. PO4
64. O2

### EOG channels（4）

| Channel | 說明 |
|---|---|
| LHEOG | 左側水平 EOG |
| RHEOG | 右側水平 EOG |
| UVEOG | 上方垂直 EOG |
| LVEOG | 下方垂直 EOG |

### Mastoid channels（2）

| Channel | 說明 |
|---|---|
| LMAST | 左側乳突 |
| RMAST | 右側乳突 |

### 駕駛訊號 channels（4）

| Channel | 說明 |
|---|---|
| LN | 車輛偏離車道中心的距離，單位為公尺 |
| ANG | 方向盤偏轉角度，單位為度 |
| SP | 車速，單位為 mph |
| SD | 車速偏差 |

## `.set` 中實際出現的 Task Events

| Event 編號 | 次數 | 說明 |
|---:|---:|---|
| 1111 | 27 | 左向擾動開始（Start of left perturbation） |
| 1112 | 27 | 左向擾動結束（End of left perturbation） |
| 1121 | 30 | 右向擾動開始（Start of right perturbation） |
| 1122 | 30 | 右向擾動結束（End of right perturbation） |
| 1211 | 1 | 開始向前駕駛（Start driving car forward） |
| 1212 | 1 | 結束向前駕駛（End driving car forward） |
| 3111 | 1 | Trial 開始（Start of a trial） |
| 3112 | 1 | Trial 結束（End of a trial） |
| 3200 | 23 | 高擾動率、低視覺複雜度條件 |
| 3310 | 1 | 直線道路情境（Scenario is a straight road） |
| 4210 | 19 | 車輛從左側或右側進入定義的行駛車道 |
| 4220 | 12 | 車輛移至定義車道的右側 |
| 4230 | 8 | 車輛移至定義車道的左側 |
| 4311 | 57 | 駕駛開始修正車道位置 |
| 4312 | 54 | 駕駛完成車道位置修正 |
| **合計** | **292** | |

