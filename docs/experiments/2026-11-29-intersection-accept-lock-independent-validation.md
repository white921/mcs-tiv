# 交差点Accept後判断ロック0.7秒の独立検証

- 台帳ID: `2026-11-29-intersection-accept-lock-independent-validation`
- 状態: `planned`
- 分類: `formal independent validation`

## 目的

交差点の提案方式が山下TIVtepを安定して上回らない原因候補として、Accept後に判断を
1.0秒固定する更新周期を検証する。development sweepで選んだ0.7秒が、未使用の
Eval.3/5固定入力でも1.0秒対照を悪化させず、山下方式との差を縮めるかを事前固定比較する。

## 選定根拠

[Accept後判断ロック中間周期スイープ](2026-11-29-intersection-accept-lock-sweep.md)では、
0.7秒がEval.3とEval.5の両方で1.0秒対照より平均速度を下げず、平均停止時間を増やさず、
適格候補中の最悪形状相対速度差が最大だった。ただし速度差の95% bootstrap区間は
両形状で0をまたいだため、本実験を独立確認とする。

選定summaryはUbuntuData上の
`intersection-accept-lock-sweep-summary-20261129.json`、SHA-256は
`0c9dc255d7c349824caf3465245ef8e5ab94f852a6dfcb899f87386813e9e71d`。

## 条件

| 形状 | 交通量 (veh/h) | seed | 方式 | run |
| --- | --- | --- | --- | ---: |
| Eval.3 T字路 | 500 / 500 / 500 | 33–42 | Accept 0.7秒 / Accept 1.0秒 / 山下TIVtep | 30 |
| Eval.5 十字路 | 300 / 300 / 300 / 300 | 33–42 | Accept 0.7秒 / Accept 1.0秒 / 山下TIVtep | 30 |

- 合計60 run、各600秒、Bus比25% fixed-nearest、Python 3.15.1、SUMO 1.28.0。
- 提案2方式は`lambda=0.95`、generic lock 1.0秒、Reject lock 1.0秒、lane metadata
  heading fallback有効を固定し、Accept lockだけ0.7秒と1.0秒で変える。
- 山下方式はTIVtep。形状・seedごとに3方式で同一固定入力を使う。
- seed 33–42は、本原因系列のEval.3/5 development選定と2026-11-27最終holdoutに
  使用していない。入力は起動前にPython 3.15.1で生成し、Gitとpreflightでhashを固定する。
- machine-wide 15 SUMOのwork-conserving queueで実行する。順序は形状→方式→seed、
  方式は0.7秒候補→1.0秒対照→山下方式とする。
- 失敗時は新規投入を停止し、失敗runを自動再実行しない。

## 事前固定した判定

1. 60/60正常終了、完全性監査、物理衝突0、source・固定入力・実行条件一致を必須とする。
2. 形状ごとに同一seedの対応差を計算し、全車平均速度、停止時間、急減速時間を比較する。
3. 0.7秒候補が1.0秒対照に対し、Eval.3とEval.5の両方で平均速度を下げず、
   平均停止時間を増やさない場合だけ、交差点共通のAccept後周期として採用する。
4. 山下方式に対して両形状で平均速度が高いかを別判定する。両形状の対応bootstrap
   95%区間下限が0を超えた場合だけ、強い速度改善証拠とする。
5. 点推定だけが正でも区間が0をまたぐ場合は条件付き証拠とし、一般的優越性を主張しない。
6. 0.7秒が1.0秒対照を両形状で保てない場合、固定周期調整を採用せず、
   判断再評価とAccept済み経路更新を分離するevent-driven設計へ戻る。

## 実行・保存

- scheduler: `scripts/run_universal_lambda095_holdout.py`
  の`intersection-accept-lock-validation` profile。
- input generator: `scripts/generate_intersection_accept_lock_validation_inputs.py`。
- finalizer: `scripts/finalize_intersection_accept_lock_validation.py`。
- source branch: `codex/intersection-heading-diagnostic`。
- source commit: 起動前のclean commitを記録する（未確定）。
- unit: `mcs-intersection-accept-lock-validation-20261129.service`（予定）。
- raw output: sgnlabのUbuntuData上に作る専用clean worktreeの`results/runs/`（予定）。
- 正式raw artifactは外部保存先が決まるまでUbuntuDataに保持し、storageを`pending`とする。
- smokeは正式run成功後に削除する一時artifactとし、正式結果の代わりに使わない。

## 制約

- 結論はEval.3 500/500/500とEval.5 300/300/300/300に限る。
- 0.7秒はdevelopment sweepを見て選んだ値であり、本実験はその再現性検証である。
- 本実験で改善しなくても、後続車影響項そのものの無効性までは意味しない。交差点特有の
  複数方向・複数競合点とAccept済み経路更新の結合を切り分ける必要が残る。
