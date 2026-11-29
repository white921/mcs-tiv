# 交差点Accept後判断ロック0.7秒の独立検証

- 台帳ID: `2026-11-29-intersection-accept-lock-independent-validation`
- 状態: `running`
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

## 現時点の原因整理

「合流では山下TIVtepより良いが、交差点では安定して良くならない」理由について、
完了済み実験から言える範囲を次のように分ける。

### 確認済み

1. 最終holdoutの速度差は、Eval.7合流が`+5.74%`・9/10 seed・95%区間正、
   Eval.3が`+3.99%`・5/10、Eval.5が`+1.03%`・6/10で、交差点2形状の区間は0をまたいだ。
2. 同holdoutの機序集計では、1判断あたり平均後続車数がEval.7で17.39台、Eval.3で
   6.00台、Eval.5で2.86台だった。重み付きfollow/time比は1.730、0.412、0.230、
   山下方式との判断不一致率は14.49%、7.88%、7.00%である。合流では追加した
   後続車項が交差点より強く、頻繁に判断を変えている。
3. 交差点のunsupportedは約8.5%あり、保存理由は停止軌跡のheading/yaw欠損だった。
   lane metadata fallbackでunsupportedを0%にしたが、Eval.5は速度`-0.2994 m/s`、
   停止`+78.30 s`と悪化した。よってheading欠損は評価不能の直接原因だが、性能差の
   単独原因ではない。評価対象を増やせば良くなるという仮説は反証された。
4. Accept/Reject共通lockを1.0秒から0.1秒へ短縮すると、Eval.5は速度`+0.3094 m/s`、
   Eval.3は`-0.3468 m/s`だった。Eval.3では判断`+898`、右側流入2経路の停止`+453.0 s`で、
   同じ中央競合の再判断・経路生成・適用・消失を繰り返すchurnが確認された。固定1.0秒は
   T字路ではdebounce、十字路の一部では古い判断の保持として逆向きに作用する。
5. Reject後lockは、Rejectしたpath IDが`yetJudgedList`へ入り、同一lock keyが1秒未満に
   再登場しないため現経路では到達不能だった。交差点差を生んだ調整対象は、Accept後の
   判断再評価とAccept済み代替経路更新の結合である。

### まだ仮説である部分

- 合流は単一の下流回廊へ多くの後続車が収束するため、現行の同一車線・下流回廊中心の
  捕捉範囲と整合する。一方、交差点では方向・turn・競合点が分かれ、少数の捕捉車へ
  大きな影響を帰属した結果、全体最適とずれる可能性がある。
- Accept後の判断再評価と経路更新を同じ固定周期で抑える設計が、複数競合点でのchurnと
  古い経路保持を同時に生む可能性がある。0.7秒はこの副作用を弱めるdevelopment候補だが、
  構造的な解決であることはまだ確認されていない。

したがって本独立検証は、原因全体を「周期」に還元する試験ではない。0.7秒が再現すれば
Accept後結合の寄与が支持される。再現しなければ、周期探索を終了し、方向・turn・競合点別の
捕捉範囲を測定したうえで、判断再評価とAccept済み経路更新を分離する設計へ進む。

## 0.7秒不採用時の次設計gate

現実装のlock keyは`(receiver, sender, desired_path_id)`である。Accept判定時には同時に
代替経路を生成し、Acceptならその経路をagreement待ちまたはplanned pathへ適用する。
同一desired path IDはlock中に処理全体が抑止される一方、新しいpath IDは即時に新規判断される。
したがって現状の固定周期は、判断の安定化と経路更新頻度を同じkey・同じ時間で結合している。

0.7秒が事前gateを満たさない場合だけ、次を満たすevent-driven診断実装を検討する。

1. Acceptの意思だけを識別子として保持し、古い代替軌跡、agreement packet、速度指令は保持しない。
2. 実行用代替経路は現時点の車両状態から再生成し、物理実行可能性と衝突回避を毎回検査する。
3. sender、物理競合領域、参加車両集合、希望経路消失、実行可能性のいずれかが変われば、
   時間切れを待たず意思を破棄して判断をやり直す。
4. desired path IDの更新だけでは同じ物理競合を別判断として再発火させない。ただし、以前試した
   agreement leaseのように古いAcceptを無条件再利用せず、参加車両集合と競合領域一致を必須とする。
5. `intent_created/refreshed/released`、release理由、経路再生成、適用、取消を診断ログへ残し、
   Eval.3のRB/RL停止増加とEval.5 seed 15/20のReject増幅がどう変わるかを先に測る。

この設計は、既存の二段階合流実装にある「識別子だけのreservation、軌跡・速度指令を保持しない、
sender/participant/path消失でrelease」という境界を参考にできる。ただし交差点へそのまま適用せず、
まず既存traceから安定した物理競合keyを定義し、回帰テストと15-run development診断を用意する。
独立検証の結果が出る前に挙動変更や次batch起動は行わない。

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
- source commit: `76bfc3d78f40a93c69bf272873b74cb6d3215a25`。
- unit: `mcs-intersection-accept-lock-validation-20261129.service`。
- raw output: sgnlabのUbuntuData上のclean detached worktree
  `mcs-tiv-intersection-accept-lock-validation-control/results/runs/`。
- 正式raw artifactは外部保存先が決まるまでUbuntuDataに保持し、storageを`pending`とする。
- smokeは正式run成功後に削除する一時artifactとし、正式結果の代わりに使わない。

## 制約

- 結論はEval.3 500/500/500とEval.5 300/300/300/300に限る。
- 0.7秒はdevelopment sweepを見て選んだ値であり、本実験はその再現性検証である。
- 本実験で改善しなくても、後続車影響項そのものの無効性までは意味しない。交差点特有の
  複数方向・複数競合点とAccept済み経路更新の結合を切り分ける必要が残る。

## 2026-11-29 起動

- Python 3.15.1で新規固定入力20本を生成し、同版で再生成一致を確認した。Gitへ固定した
  source commitは`76bfc3d78f40a93c69bf272873b74cb6d3215a25`。
- sgnlab上のclean detached worktreeで16件の対象テスト、実験台帳監査、formal preflightが
  成功した。preflightはPython 3.15.1、SUMO 1.28.0、既存SUMO 0、60 task、15 slot、
  20固定入力hash、source cleanを確認した。
- 正式投入前の10秒smoke 6 runは全て正常終了し、物理衝突0。各形状で3方式の固定入力hashが
  一致し、候補Accept 0.7秒、対照Accept 1.0秒、Reject 1.0秒、heading fallback、山下方式の
  設定readbackも一致した。smoke rawはUbuntuData上の
  `intersection-accept-lock-validation-smoke-20261129/`に正式成功まで一時保持する。
- 09:54 JSTにuser systemd unitで起動した。invocation IDは
  `c26334eca22c477ebab14f80545abdfe`。起動readbackはunit `active/running`、
  experiment manifest 6、run manifest 15、SUMO 15/15だった。
- 初期15 slotは事前順序どおり、Eval.3候補10 runとEval.3対照5 run。全15 manifestで
  source、開始時clean、600秒、`lambda=0.95`、Accept/Reject lock、heading fallbackが一致した。
- 失敗runは自動再実行しない。失敗時は新規投入を停止し、証拠を保持して判断を待つ。
- 完了後処理の取りこぼしを避けるため、専用user systemd unit
  `mcs-intersection-accept-lock-validation-finalize-20261129.service`を10:12 JSTに起動した。
  invocation IDは`ab7641b6ba2f40beb9dcac66f68c1dc0`。主unitが停止するまで待機し、
  6 context completed、60 run exit 0、source unchanged、残存SUMO 0を満たす場合だけ
  finalizerを実行する。gate不成立またはfinalizer失敗時は自動再実行しない。
