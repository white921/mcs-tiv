# 合流シナリオ専用・後続車影響正規化development

- 台帳ID: `2026-11-30-merge-follower-normalization-development`
- 状態: `completed`
- 実行経過: 初回起動はincomplete、再利用付きv2は20/20完了
- 分類: `diagnostic`（方式選定用development screening）
- 対象: Eval.7合流、合流側1000／本線側1000 veh/h

## 目的

3形状で同一の判断式とlambdaを使う制約を外し、合流シナリオの交通性能に合わせて
後続車影響の集約方法を選定する。MCM、Accept/Reject交渉、到着時刻項、10秒予測、
後続車の反実仮想予測は共通のまま維持し、`Z_follow`の正規化だけを比較する。

既存の合流developmentでは、`N_max=40`の現行式において`lambda=0.525`が
1000/1000 veh/h・seed 33–42の全車平均速度で名目1位だった。交通量300、500、700、
1000、1200 veh/hの5条件でも、`lambda=0.525`は共通lambda候補`0.95`より全車・
合流側速度と停止時間が良好だった。ただし`0.525`と`0.60`の一般的な優劣、および
未試行式の性能は未確認である。

## N_maxとlambdaの扱い

現行式は次式である。

```text
M = (1-lambda) Z_time + lambda Z_follow
Z_follow = sum(I_i) / N_max
```

`T_pred`と`N_max`が固定なら、判定境界に効く実効係数は
`lambda / ((1-lambda) N_max)`である。したがってlambdaと`N_max`を同時に性能合わせで
探索すると、同じ判定境界を持つ重複候補が生じる。

合流の`N_max=40`は、200 m通信範囲に対し、車長5 mと最小車間5 mから1車線20台、
同方向2車線で最大40台とした幾何上限である。既存の全期間eventでも後続車数の最大は
39だったため、本developmentでは`N_max=40`を物理上限として固定する。交差点形状では
別の道路構造に基づく`N_max`を後続実験で定義し、本記録には混ぜない。

## 事前診断

最終共通lambda holdoutのEval.7提案、seed 23–32から、各run先頭500件まで保存された
`deceleration-audit.json`を再集計した。評価済み4,942判断の後続車数は中央値17だったが、
これは時系列先頭側に偏るcapped sampleだった。

再利用予定の現行式`lambda=0.525`、seed 33–42の既存`prediction-events.jsonl.gz`を
全件stream集計すると、10秒horizonを完了した28,268 eventの後続車数は中央値25、
平均23.771、10%点18、25%点22、75%点26、95%点30、99%点34、最大39だった。
先頭500件の中央値17は混雑形成前へ明確に偏っていた。prediction eventはhorizon完了分に
限られるため全評価判断そのものではないが、lambda初期合わせには17より25を採用する。
新規runでは全評価判断の後続車数を`deceleration-audit.json`内の小さなhistogramとして
集計し、詳細判断は従来どおり先頭500件に制限する。

同じ保存状態を再スコアすると、現行`lambda=0.525`は2,405/4,942件をAcceptした。
平方根型`lambda=0.40`は30件、1台平均型`lambda=0.30`は53件で現行判断と異なった。
再スコアは判断変更後の交通状態を更新しないため、候補が異なる判断を生じる確認だけに使い、
性能の良否はSUMO実行で評価する。

## 比較候補

各`I_i`は従来どおり、AcceptとRejectの10秒速度差積分を許容速度と予測時間で正規化した
符号付き後続車影響とする。`n`はその判断で評価できた後続車数である。

| tag | `Z_follow` | lambda | 選定理由 |
| --- | --- | ---: | --- |
| `maximum-l0525` | `sum(I_i)/40` | 0.525 | 合流developmentの既存名目候補 |
| `sqrt-l0466321` | `sum(I_i)/sqrt(n*40)`、`n=0`は0 | 0.4663214829 | 後続車数への線形依存を弱める |
| `mean-l0408560` | `sum(I_i)/n`、`n=0`は0 | 0.4085603113 | 後続車数に依存しない1台平均の強いアブレーション |

後二候補のlambdaは、既存の全期間eventで得た中央値`n_ref=25`において、現行候補との
実効係数を一致させた初期値である。

```text
lambda / ((1-lambda) D)
D = 40, sqrt(25*40), 25
```

lambda自体を最適化した値ではない。まず式の後続車数依存を比較し、採用候補についてのみ
lambdaを追加探索する。この調整に使用したseed 33–42は独立評価には再利用しない。

## 実行条件

| 項目 | 条件 |
| --- | --- |
| ケース | Eval.7 |
| 交通量 | 合流側1000／本線側1000 veh/h |
| seed | 33–42（方式選定に使用済みのdevelopment seed） |
| 時間 | 600 s |
| Bus比率 | 25% fixed |
| 固定入力 | `fixed_inputs/thesis/eval7-flow-sweep/requesting-1000-accepting-1000/seed-{seed}.jsonl` |
| 共通条件 | `T_pred=10 s`、`N_max=40`、現行MCM・交渉・予測器 |
| 並列 | machine-wide最大15 SUMO、`candidate -> seed`順の共有queue |
| 分類 | 既存10 run + 新規20 runのdiagnostic development |
| 実行ソース | `9467383ce714125e054d4f1a3aa073ef3f57f567`（clean） |
| 出力 | UbuntuData上の専用worktree、外部artifact保存先はpending |

## 既存結果の再利用

現行式`sum(I_i)/40, lambda=0.525`は再実行しない。次の既存10 runを比較対象に使う。

- branch: `origin/codex/normalized-convex-lambda0525-600s-20261119`
- directory: `results/runs/normalized-convex-lambda0525-eval7-r1000-a1000-seeds33-42-600s-20261119`
- source commit: `e0f36fc461a37e179bf831121ef01b982c5121db`
- Python 3.15.1、SUMO 1.28.0、600秒、seed 33–42、1000/1000、Bus 25% fixed
- 10/10で`exit_code=0`、`source_unchanged=true`、物理衝突0
- seed別固定入力SHA-256は現行worktreeの同じ10ファイルと一致

旧sourceから新sourceまでの`func/`差分は、正規化方式selectorとその記録の追加だけであり、
`maximum-followers`の計算経路は旧式と同一である。したがって現行式を再実行せず、平方根型・
平均型だけを同じseedと固定入力で追加する。新規runでは巨大な
`prediction-events.jsonl`を無効にし、全判断の`n` histogram、compact metrics、
物理衝突、最大500件の判断詳細だけを残す。

v2の60秒smokeは平方根型・平均型とも`exit_code=0`、`source_unchanged=true`、
物理衝突0だった。各32評価の全件がhistogramに入り、詳細recordも32件、
`prediction-events.jsonl`は生成されなかった。正式v2成功までrawを次に保持する。

`/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv-smoke-artifacts/20261130-merge-follower-normalization-histogram`

各方式のseed 33、30秒smokeを正式出力とは別に実行し、3方式すべてが成功した場合だけ
600秒batchへ進む。smokeは正式batch成功後に削除し、rawをcommitしない。

smokeは3方式とも`exit_code=0`、`source_unchanged=true`、固定入力SHA-256
`351b1de9041108a743a1d48dbb77f0a362b0909adadc6c257ad646380657972c`、
物理衝突0だった。manifestと`deceleration-audit.json`には指定した方式とlambdaが
記録された。30秒以内には交渉判断が発生しなかったため、smokeの交通性能値は方式比較に
使用しない。rawは正式batch完了まで次に退避している。

`/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv-smoke-artifacts/20261130-merge-follower-normalization`

## 採否基準

1. 全runの終了コード、source unchanged、固定入力hash、Python/SUMO版、600秒到達、
   必須artifact、物理衝突を先に監査する。
2. 全車平均速度を主指標とし、合流側・本線側速度、停止、急減速、流出台数、未挿入、
   残留、Accept率、最悪seedを併記する。
3. 現行候補との差を同一seedで計算し、平均だけでなくseed別方向とbootstrap区間を示す。
4. 物理衝突が発生した候補、または本線側改善と引き換えに合流側・全体を明確に悪化させる
   候補は採用しない。
5. 名目候補が得られても本batchは方式選定用であり、新しい未使用seedによる独立holdoutを
   通るまでは一般的優越性を主張しない。

## 実装と再現情報

- branch: `codex/merge-follower-normalization-development`
- worktree: `/Users/shige/Documents/重野研/卒論研究/mcs-tiv-merge-follower-normalization`
- Ubuntu worktree: `/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv-merge-follower-normalization`
- 初回停止unit: `mcs-merge-follower-normalization-development-20261130.service`
- 初回停止invocation ID: `5f6bac1c533e432aa4633ef9c7525049`
- 初回起動日時: 2026-11-30 14:52 JST
- v2 systemd unit: `mcs-merge-follower-normalization-v2-20261130.service`
- v2 invocation ID: `2e6c5f2bf79f4546934ac10915bfadb1`
- v2起動日時: 2026-11-30 15:32 JST
- 監視heartbeat: `mcs-2`（30分間隔で開始、60%以降10分、完了後停止）
- v2出力:
  - `results/runs/merge-follower-normalization-sqrt-l0466321-development-v2-20261130`
  - `results/runs/merge-follower-normalization-mean-l0408560-development-v2-20261130`
- `maximum-followers`を既定値とし、既存実験の挙動を変更しない。
- 選択方式、実際の除数、後続車数、lambdaを判断記録とmanifestへ保存する。
- 実行ソースcommit、Ubuntu unit、invocation ID、出力場所は起動時に追記する。

## 結果

2026-11-30、起動後に要求する正規化区間の認識差が判明したため停止した。ユーザーが
要求する各項の区間はlambda適用前の`[0, 1]`だが、実行ソースの`I_i`、`Z_follow`、
`Z_time`、結合marginは符号付き`[-1, 1]`である。絶対値上限は保証されていたものの、
負値を許すため要求とは一致しない。

停止時点で、現行方式10 runと平方根方式5 runが起動済み、平均方式は未起動だった。
完走runは0、`simulation_finished` eventは0。unit停止後のSUMO残留は0。性能比較には
使用しない。未完了rawはpushせず、次に保持する。

`/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv-incomplete-artifacts/20261130-merge-follower-normalization-signed-range`

その後、正規化凸結合式は導入時から各項・結合marginとも`[-1, 1]`であり、`[0, 1]`は
lambdaの定義域だったことを再確認した。ユーザー確認により符号付き`[-1, 1]`を維持する。
この初回未完了出力は再利用せず、既存成功runの再利用と新規20 runで比較をやり直す。
v2の20 runは2026-12-01に20/20完了した。終了コード、source commit・clean状態、
lambda、固定入力、Python/SUMO版、600秒到達、必須artifact、物理衝突を監査し、
全runが合格した。物理衝突は0件だった。

| 正規化方式 | lambda | 全車速度 [m/s] | 停止 [s] | 流出 | Accept率 | 最悪seed速度 [m/s] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `maximum-followers` | 0.525 | **4.7192** | **3282.80** | **232.1** | 42.85% | **4.3724** |
| `sqrt-followers` | 0.4663214829 | 4.6000 | 3559.45 | 229.2 | 41.64% | 3.9702 |
| `mean-followers` | 0.4085603113 | 4.4353 | 3954.03 | 224.9 | 40.98% | 3.7872 |

`maximum-followers`は既存の監査済み10 run、後二方式は今回の新規20 runである。
同じseed・固定入力における点推定では現行`maximum-followers`が主指標の全車速度、
停止、流出、最悪seedで名目上最良だった。平方根型は平均型より良好だったが、現行式を
上回らなかった。このseed集合は方式開発に使用済みなので、一般的優越性は主張しない。

### 後始末

新規20 runは各runの再生成可能な`source/`複製を削除し、条件別
`diagnostic-summary.json`、run別`diagnostic-run-summary.json`、
`retention-audit.json`、条件別`post-run-audit.json`を生成した。
compact metrics、減速・TIV監査、物理衝突記録、stdout/stderrは保持している。
両条件の`post-run-audit.json`は`ok: true`である。

正式run成功後、正規化比較のsmoke rawは削除した。初回停止分は失敗原因の証拠として
`mcs-tiv-incomplete-artifacts/20261130-merge-follower-normalization-signed-range`に保持し、
正式結果には使用しない。

