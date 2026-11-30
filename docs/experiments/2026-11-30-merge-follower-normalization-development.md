# 合流シナリオ専用・後続車影響正規化development

- 台帳ID: `2026-11-30-merge-follower-normalization-development`
- 状態: `completed`（v2は20/20本完走、初回起動はincomplete）
- 分類: `diagnostic`（方式選定用development screening）
- 対象: Eval.7合流、合流側1000／本線側1000 veh/h
- v2終了: 2026-12-01 03:31 JST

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
全件stream集計すると、28,268 eventの後続車数は中央値25だった。この初期集計には
フォールバック40件と予測期間が一部のみ観測された提案判断494件も含まれていた。完了監査で
提案評価の全件を復元した結果も中央値25で、lambdaの初期設定はこの25を基準にした。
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
物理衝突、最大500件の判断詳細を残す。SUMO設定が出力するFCDもUbuntuDataに保持し、
挿入・流出・残留の集計に使用した。

v2の60秒smokeは平方根型・平均型とも`exit_code=0`、`source_unchanged=true`、
物理衝突0だった。各32評価の全件がhistogramに入り、詳細recordも32件、
`prediction-events.jsonl`は生成されなかった。正式v2の完了監査までの一時保管先を以下に示す。

`/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv-smoke-artifacts/20261130-merge-follower-normalization-histogram`

初回起動前には各方式のseed 33、30秒smokeを正式出力と別に実行した。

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

## 初回起動の停止記録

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
v2では既存成功10本を対照として再利用し、新規20本で比較を実施した。

## v2結果

### 完走・監査

- 新規20/20本が600秒まで完走し、失敗・欠損・物理衝突は0。終了コード0、開始時clean、
  source unchanged、実行commit、Python 3.15.1／SUMO 1.28.0、方式とlambdaを全件確認した。
- 対照を含む30本で、対応するseedの固定入力ファイルSHA-256と600秒prefixのSHA-256が一致した。
- 新規20本で後続車数ヒストグラムの総件数と評価成功数、台数の加重合計と`follower_profiles`が一致した。
  判断詳細は各run最大500件、予測イベントログの生成なし。標準出力・標準エラーに重大警告はなく、
  実機SUMOは最大15 process、枠超過なし。対象unitは正常終了した。

### 交通性能

| 方式（λ） | 全車速度 [m/s] | 合流側 [m/s] | 本線側 [m/s] | 停止 [s] | 急減速 [s] | 流出 [台] | 未挿入 [台] | 残留 [台] | Accept率 | 最悪seed・全車速度 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 現行（0.525） | 4.7192 ± 0.1899 | 2.6146 | 8.8588 | 3282.80 | 6.41 | 232.1 | 58.2 | 41.7 | 42.85% | 34・4.3724 m/s |
| 平方根（0.466321） | 4.6000 ± 0.3436 | 2.5726 | 8.4517 | 3559.45 | 5.81 | 229.2 | 59.9 | 42.9 | 41.63% | 42・3.9702 m/s |
| 1台平均（0.408560） | 4.4353 ± 0.3862 | 2.5080 | 7.9030 | 3954.03 | 5.85 | 224.9 | 61.8 | 45.3 | 40.80% | 33・3.7872 m/s |

全車速度は10 seedの平均±標本標準偏差。Accept率は全runの受信車判定を合算した比率。
流出はFCDに現れた車両数から599.9秒の残留を引いた値。未挿入は固定入力の予定332台と
FCDで確認した挿入台数との差。全方式で同じ指標定義を使用した。

| 対応差（候補−現行） | 全車速度差 [m/s] | 95%区間 [m/s] | 候補が上回ったseed |
| --- | ---: | ---: | ---: |
| 平方根−現行 | −0.1193（−2.53%） | [−0.3135, +0.0370] | 2/10 |
| 1台平均−現行 | −0.2839（−6.02%） | [−0.5083, −0.0649] | 2/10 |

区間は対応するseed差を20万回復元抽出したpercentile bootstrap。副指標を含む各seedの値、
対応差、区間、今回の監査結果は[機械可読の集計](2026-11-30-merge-follower-normalization-results.json)に記録した。

### 後続車数

| 方式 | 評価成功数 | 平均 | 中央値 | p10 | p25 | p75 | p90 | p95 | p99 | 最大 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 現行 | 28,228 | 23.804 | 25 | 18 | 22 | 26 | 28 | 30 | 34 | 39 |
| 平方根 | 27,604 | 24.308 | 25 | 17 | 22 | 27 | 30 | 32 | 36 | 40 |
| 1台平均 | 27,152 | 24.916 | 25 | 17 | 23 | 28 | 32 | 34 | 37 | 40 |

全期間の評価成功イベントをまとめ、分位点はnearest rankで計算した。現行式は既存イベントを
提案法に絞り、10秒の一部だけ観測された末尾494件も含めて復元した。seedごとに件数・台数の
加重合計を既存監査カウンターと照合し、すべて一致した。新規方式の評価不能は平方根で
44/27,648件（0.16%）、1台平均で182/27,334件（0.67%）。母数は各方式の評価試行数。

### 採否と限界

この合流条件では現行式λ=0.525を維持する。新規2候補は急減速時間の平均が約0.6秒短かったが、
全車・合流側・本線側の速度、停止時間、流出台数はいずれも現行式が良好だった。
平方根型の全車速度差の95%区間は0をまたぎ、1台平均型はこのseed集合で平均低下が示された。
結果の適用範囲は今回の正規化方式とλの組み合わせ、交通量1000/1000、既使用の10 seedであり、
正規化単体の効果や未使用seedでの一般化は未検証。

