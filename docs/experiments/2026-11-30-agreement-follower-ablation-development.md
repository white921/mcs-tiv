# 合意完了時再判定・後続車モデル 2×2 development

- 台帳ID: `2026-11-30-agreement-follower-ablation-development`
- 状態: `planned`
- 待機条件: 先行20 runがすべて投入済みになった後、空きslotへ追加
- 分類: `diagnostic`
- 対象: Eval.7合流、合流側1000／本線側1000 veh/h

## 目的

Accept時の初回予測から合意完了までの状態変化と、後続車の閾値型追従モデルを
独立に切り分ける。合意完了時再判定とIDM後続車モデルの主効果と併用効果を、
同一seed・同一固定入力の2×2対応比較で確認する。

合意完了時再判定は、初回Acceptを仮承認とし、全合意ID受信後に同じ送信者・
path IDの最新MCMから再評価する。有害または再評価不能なら代替経路を適用せず、
元の予定経路を維持する。IDMはMCMで送信した車種別の加速度、減速度、tau、
minGap、許容速度を使う。

## 比較条件

| tag | 後続車モデル | 合意完了時再判定 | 位置づけ |
| --- | --- | --- | --- |
| A | `legacy-gap` | off | 現行挙動の同一source対照 |
| B | `legacy-gap` | on | 合意待ち対策のみ |
| C | `idm` | off | 後続車モデル変更のみ |
| D | `idm` | on | 両方 |

4条件×10 seedで40 run。この前にseed 33、60 sのsmokeを各条1本実行し、
4本すべてが正常終了した場合だけ正式batchへ進む。

| 項目 | 条件 |
| --- | --- |
| seed | 33–42 |
| 時間 | 600 s |
| Bus比率 | 25% fixed |
| 固定入力 | `fixed_inputs/thesis/eval7-flow-sweep/requesting-1000-accepting-1000/seed-{seed}.jsonl` |
| 後続車影響正規化 | `sqrt-followers` |
| lambda | `0.4663214828907273` |
| 並列上限 | machine-wide 15 SUMO |
| 実行ソース | `c91edf9226d4e8e7e53b30479fbbe011be4914b9` (clean) |
| 実行環境 | Python 3.15.1、SUMO 1.28.0 |

- Ubuntu worktree: `/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv-agreement-follower-model`
- 取消済み初回unit: `mcs-agreement-follower-ablation-queued-20261130.service`
- 取消済みinvocation ID: `dc9bac5af19e47b8b0d9fbaaae62ef91`
- 共有queue unit: `mcs-agreement-follower-ablation-shared-queue-20261130.service`
- invocation ID: `b841c361741e454b84c3f4b521e0f9c5`
- 共有queue登録時刻: 2026-11-30 20:59 JST

`sqrt-followers`は過去の合流developmentで本線側の負担をmeanより抑えた次候補である。
先行20 runの結果を見て本実験の条件を事後変更しないため、queue登録時に固定する。
このseed集合は方式開発に使用済みであり、結果は一般的優越性の証拠には使わない。

## queueと安全条件

先行unit `mcs-merge-follower-normalization-v2-20261130.service`が持つ20 runの
`slot_filled`が20件になるまで待機する。その時点で先行queueに未投入分はなく、
後続queueが先行runを追い越すことはない。

1. 先行20 runの全タスクが投入済み。
2. sqrt・meanの両manifestが`running`または`completed`。
3. 両出力のactive manifest数と機械全体のSUMO数が一致し、合計15本未満。
4. 実行worktreeが指定commitでclean。
5. 空きslotで1本ずつ実行する4条件のsmokeがすべて成功。

queueは条件A→B→C→D、各条件内はseed 33→42の順で投入する。
15 slotを先行出力と共有し、先行runの完了で空いたslotへ順次投入する。
先行または新規runの失敗、source変更、15 SUMO超過を検出した場合は未投入分を中止する。

## 出力予定

- `results/runs/agreement-follower-a-legacy-no-revalidation-development-20261130`
- `results/runs/agreement-follower-b-legacy-revalidation-development-20261130`
- `results/runs/agreement-follower-c-idm-no-revalidation-development-20261130`
- `results/runs/agreement-follower-d-idm-revalidation-development-20261130`

smoke rawは正式batch成功まで次に保持し、成功後に削除する。

`/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv-smoke-artifacts/20261130-agreement-follower-ablation`

## 採否基準

1. 40 runの終了・source・固定入力hash・600 s到達・物理衝突を先に監査する。
2. AとB、AとC、AとDのseed対応差を出す。B+CとDの差から併用時の相互作用も確認する。
3. 全車・合流側・本線側速度、停止、急減速、流出台数、Accept率、合意再判定の取消数を併記する。
4. 予測精度は初回Acceptと合意完了時再判定を別eventとして評価する。
5. 本batchは重大欠陥の原因切り分け用diagnosticであり、未使用seedで再現するまで最終採用にしない。

## 結果

未実行。2026-11-30 18:52 JSTに登録した初回unitは、先行20 run全部の完了待ちに
なっていたため取消した。取消時点で新規runは0、先行SUMOは15本のままである。
先行20 runの投入順を完全に優先しつつ、完了待ちにしない共有queueに置き換えた。
20:59 JSTの登録直後は先行19/20タスクが投入済み、SUMO 15本、新規run 0である。
