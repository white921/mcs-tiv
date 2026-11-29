# 実験台帳

このディレクトリを、シミュレーションの目的・条件・結果・研究判断・Git系譜を
後から追跡するための索引とする。数値と実行環境の機械的な正本は
`results/runs/<experiment-id>/`配下のmanifest、metrics、ログであり、台帳はそれらを
置き換えない。

## 証拠の優先順位

1. 各case/seedの`manifest.json`、`evaluation-metrics.json`、ログ
2. バッチの`experiment-manifest.json`、`summary.json`、`runner.log`
3. この台帳の実験記録
4. 会話、コミットメッセージ、作業メモ

数値が食い違う場合は上位の証拠を確認し、台帳を訂正する。過去実験を比較・引用する
ときは、必ず対応する実験記録とmanifestを確認する。

## Git SHAの区別

- **実行ソース**: manifestの`git.commit`。シミュレーションを開始したコード。
- **結果コミット**: 正常終了した実験ディレクトリだけを追加した専用コミット。
- **記録コミット**: 結果の解釈、限界、採否を台帳へ反映したコミット。

実行開始時にdirtyだった実験は、実行ソースSHAだけでは完全に復元できない。正式対照は
原則としてcleanなworktreeから実行し、dirtyな結果を使う場合は保存済みsourceとhashを
含めて限界を明記する。

## 運用

### 実行前

1. [`template.md`](template.md)から1バッチ1記録を作る。
2. `planned`または`running`として、目的、仮説、比較対象、固定条件、採否基準を書く。
3. 一覧へ追加し、`python3 scripts/audit_experiment_ledger.py`で状態の一致を確認する。

### 正常終了後

1. 全Runの`exit_code: 0`、`source_unchanged: true`とバッチの正常完了を確認する。
2. runner/stdout/stderr/SUMOログ、必須artifact、物理衝突、既知警告を確認する。
3. case別・seed別の主要指標と比較対象との差を書く。
4. 結果ディレクトリだけを専用commitでpushし、結果コミットSHAを記録する。
5. 結論、限界、採否、次の判断を記録し、この一覧の状態を更新する。

失敗・未完了実験も削除せず、`failed`または`incomplete`として原因と再利用できない
範囲を残す。ただし失敗・未完了の結果はpushしない。

## 現在の実験

| 状態 | 開始日 | 実験 | 記録 |
| --- | --- | --- | --- |
| planned | 2026-11-29 | 交差点Accept後判断ロック0.7秒の独立検証 | [記録](2026-11-29-intersection-accept-lock-independent-validation.md) |
| completed | 2026-11-29 | 交差点のAccept後判断ロック中間周期スイープ | [記録](2026-11-29-intersection-accept-lock-sweep.md) |
| completed | 2026-11-29 | 交差点のAccept/Reject別判断ロック要因退化診断 | [記録](2026-11-29-intersection-decision-outcome-lock-factorial.md) |
| completed | 2026-11-29 | 交差点の判断ロック周期アブレーション | [記録](2026-11-29-intersection-decision-lock-cadence-ablation.md) |
| completed | 2026-11-28 | 形状別 heading/yaw unsupported 帰属診断 | [記録](2026-11-28-topology-heading-attribution-diagnostic.md) |
| completed | 2026-11-28 | 交差点のlane metadata heading fallbackアブレーション | [記録](2026-11-28-intersection-lane-heading-fallback-ablation.md) |
| completed | 2026-11-27 | 3シナリオ共通 lambda 0.95の最終holdout | [記録](2026-11-27-universal-lambda095-final-holdout.md) |
| completed | 2026-11-23 | 全シナリオ共通lambda選定のEval.3/5広域スイープ | [記録](2026-11-23-universal-lambda-eval35-wide-sweep-development.md) |
| completed | 2026-11-22 | 正規化凸結合式 lambda 0.525・Eval.3/5 600秒正式比較 | [記録](2026-11-22-normalized-convex-lambda0525-eval35-600s-formal.md) |
| completed | 2026-11-21 | 正規化凸結合式 lambda 0.525・交通量比600秒比較 | [記録](2026-11-21-normalized-convex-lambda0525-flow-sweep-600s-development.md) |
| completed | 2026-11-19 | 正規化凸結合式 lambda 0.50–0.70細密600秒スイープ | [記録](2026-11-19-normalized-convex-lambda-fine-sweep-600s-development.md) |
| completed | 2026-11-17 | 正規化凸結合式 lambda 広域600秒スイープ | [記録](2026-11-17-normalized-convex-lambda-wide-sweep-600s-development.md) |
| completed | 2026-11-17 | 正規化凸結合式 lambda 0.90・交通量比600秒比較 | [記録](2026-11-17-normalized-convex-lambda090-flow-sweep-600s-development.md) |
| completed | 2026-11-16 | 正規化凸結合式 lambda 0.90/0.95・600秒対応比較 | [記録](2026-11-16-normalized-convex-lambda090-095-600s-development.md) |
| completed | 2026-11-16 | 正規化凸結合式lambda 300秒スイープ | [記録](2026-11-16-normalized-convex-lambda-sweep-300s-development.md) |
| completed | 2026-11-15 | 正規化凸結合式・山下手法・旧実験同一seed 600秒比較 | [記録](2026-11-15-normalized-convex-seeds33-42-600s-development.md) |
| completed | 2026-11-14 | 正規化凸結合式・山下手法ペア10-seed・600秒開発比較 | [記録](2026-11-14-normalized-convex-paired-600s-development.md) |
| completed | 2026-11-14 | 正規化凸結合式・山下手法ペアsmoke | [記録](2026-11-14-normalized-convex-paired-smoke.md) |
| completed | 2026-11-12 | Eval.7の未使用lane2削除の等価性確認 | [記録](2026-11-12-lane2-removal-equivalence.md) |
| completed | 2026-11-11 | Eval.7・1200/1000の後続車損失正規化development | [記録](2026-11-11-eval7-1200-follower-loss-normalization-development.md) |
| completed | 2026-11-10 | Eval.7・1200/1000の3方式600秒stress test | [記録](2026-11-10-eval7-1200-three-method-600s-holdout.md) |
| completed | 2026-11-09 | Eval.7・300/1000の3方式600秒holdout | [記録](2026-11-09-eval7-300-three-method-600s-holdout.md) |
| completed | 2026-11-09 | Eval.7・1000/1000の3方式600秒holdout | [記録](2026-11-09-eval7-1000-three-method-600s-holdout.md) |
| planned | 2026-11-09 | Eval.7・500/1000の3方式600秒holdout | [記録](2026-11-09-eval7-500-three-method-600s-holdout.md) |
| completed | 2026-11-08 | Eval.7・700/1000 UTF追加対照 | [記録](2026-11-08-eval7-utf-700-supplementary-baseline.md) |
| planned | 2026-11-07 | Eval.7・700/1000積算方式の未使用seed独立holdout | [記録](2026-11-07-eval7-integrated-700-independent-holdout.md) |
| completed | 2026-10-30 | Eval.3/5/7・交渉単位Accept/Reject反実仮ベンチマーク | [記録](2026-10-30-decision-oracle-benchmark.md) |
| completed | 2026-10-31 | 後続車害のみ合成・未使用seed独立holdout | [記録](2026-10-31-decision-oracle-harm-only-holdout.md) |
| completed | 2026-10-31 | 反復拒否の実測待ち時間を加えた300秒交通性能試験 | [記録](2026-10-31-repeated-rejection-wait-development.md) |
| completed | 2026-11-01 | Eval.7の合流側交通量を見直す比率試験 | [記録](2026-11-01-eval7-flow-ratio-sweep.md) |
| completed | 2026-11-01 | 1秒の承諾信号再利用による交渉取消・車線端停止の診断 | [記録](2026-11-01-agreement-lease-pilot.md) |
| completed | 2026-11-01 | 合流交渉を車線端の10秒前から始める独立診断 | [記録](2026-11-01-maneuver-deadline-pilot.md) |
| completed | 2026-11-01 | 合流交渉10秒前開始の5-seed検証 | [記録](2026-11-01-maneuver-deadline-5seed-validation.md) |
| incomplete | 2026-11-01 | 合流交渉開始8秒・9秒の探索比較 | [記録](2026-11-01-maneuver-deadline-start-sweep-8-9.md) |
| completed | 2026-11-02 | 早期判断と200 m実行を分ける2段階合流交渉 | [記録](2026-11-02-two-stage-merge-negotiation.md) |
| completed | 2026-11-02 | 信号形成車群における積算・終端値アブレーション | [記録](2026-11-02-signal-release-integration-ablation.md) |
| planned | 2026-11-02 | 中負荷合流における積算・終端値アブレーション | [記録](2026-11-02-flow-ratio-integration-ablation.md) |

## 研究判断の系譜

| 実験 | 位置づけ | 確認したこと | 次へ引き継いだ判断 |
| --- | --- | --- | --- |
| 2026-11-21 正規化凸結合式lambda 0.525・交通量比600秒比較 | development | 新規35 runは物理衝突0で正常終了した。全車速度は300/500/700/1200で10.1671/8.0737/5.4467/4.5224 m/s。既存対照との差は全条件で正だったが、500・1200の山下bootstrap区間は0をまたぎ、300/500/700/1200対照にはsource差がある | 方式単独の一般的優越性は主張しない。卒論の主要比較に使うなら現行source対照を最小再実行し、負荷境界の700/1000とstress条件の1200/1000を優先する |
| 2026-11-19 正規化凸結合式lambda細密600秒スイープ | development screening | 新規60 runは物理衝突0で正常終了した。`0.525`は全車平均4.7192 m/s、最悪seed 4.3724 m/s、流出232.1台で名目1位。`0.60`との差は+0.0358 m/sだが対応bootstrap区間は0をまたいだ。`0.625/0.650`はseed 38で大きく落ち込んだ | `0.525`を固定値として採用する。真の最適値または`0.60`より一般に優れるとは扱わず、以後はlambdaを再調整せず交通量依存性と既存対照との差を確認する |
| 2026-11-17 正規化凸結合式lambda広域600秒スイープ | development screening | 新規100 runは物理衝突0で正常終了した。`0.60`は全車平均4.6835 m/s、最悪seed 4.2077 m/s、流出232.3台で粗いグリッドの平均1位。`0.50–0.80`の対応bootstrap区間は重なり、`1.00`は本線保護の代償として合流側と処理台数が大きく悪化した | `0.60`を即時確定せず、既存`0.50/0.60/0.70/0.80`を再利用して`0.55/0.65/0.75`を同一seedで追加する。その後lambdaを固定し、未使用seedで最終評価する |
| 2026-11-16 正規化凸結合式lambda 0.90/0.95・600秒比較 | development | 0.90は全車平均4.5829 m/s、0.95は4.4961 m/sで、0.90が9/10 seedで高かった。0.90−0.95は+0.0868 m/sだが対応bootstrap 95%区間は0をまたいだ。0.95は本線側速度とseed 35で良く、20 runで物理衝突0 | 次の未使用seed最終評価には0.90を進める。ただし一般的優越性は主張せず、seed 35型のtail riskと本線側トレードオフを明示的に確認する |
| 2026-11-16 正規化凸結合式lambda 300秒スイープ | development | 0.95が平均5.1339 m/s、0.90が5.1116 m/sで、両方とも80/81を上回った。一方、0.95−0.90の差は+0.0222 m/s、seed対応bootstrap区間は0をまたぎ、0.95が高いのは2/10 seedだった。50 runで物理衝突0 | 平均1位の0.95と2位の0.90は優劣不明として、両方を600秒developmentへ進める。0.93、40/41、80/81は次段候補から外す |
| 2026-11-15 正規化凸結合式・同一seed比較 | development | 新提案4.1878 m/s、新山下4.1762 m/sで平均差は+0.0116 m/s。7/10 seedで提案が高かったが、seed対応bootstrap 95%区間は0をまたいだ。20 runで物理衝突0 | 正規化による係数の解釈可能性と交通性能の優位性を分ける。新提案の速度改善は支持されたと扱わず、このseed集合を次の独立holdoutに再利用しない |
| 2026-11-12 Eval.7 lane2削除等価性 | diagnostic | 全固定入力でlane 2使用0。integrated lambda=2・1000/1000・seed 6の60秒と600秒対応実行で、判定、後続損失、速度、衝突が一致した | `main_2`は現行Eval.7の結果に影響しない未使用laneと判断し、削除可能とする。動的比較は1条件であることを限界として残す |
| 2026-10-30 反実仮ベンチマーク | development | 提案`lambda=0.25/0.5`の公称Regretは山下方式より6.1%小さかったが、不確実性区間は0をまたぎ、後続車影響項の優位性は確立しなかった | 旧120件を改善用とし、式と未使用seedを結果を見る前に固定して独立holdoutへ進む |
| 2026-10-31 後続車害のみ・独立holdout | confirmatory | `lambda=2`は交渉直後10秒の判断Regretを63.8%低減した。一方、300秒の全車平均速度は全ケースで山下方式を下回った | 交渉単位の優位性と交通全体の優位性を分ける。全体悪化の原因候補として反復拒否を調べる |
| 2026-10-31 反復拒否待ち | development | 承諾率は上がったが、山下方式より全ケースで平均速度が低く、単純な待ち時間加点は支持されなかった | この方式は採用しない。下流受入余地や実在する停止列を直接扱う必要がある |
| 2026-11-01 Eval.7交通量比率 | exploratory | 提案lambda=2は500/1000で5 seedすべて、700/1000で4/5 seedの平均速度を改善した。一方、300/1000と1000/1000では平均速度が低下し、有効性は負荷に依存した | 500を主要条件、700を境界条件の候補とするが、探索結果だけで優位性を主張せず、方式を固定して未使用seedで独立確認する |
| 2026-11-09 Eval.7・300/500/700/1000独立検証 | confirmatory | integrated lambda=2は300–500/1000で合流側を改善したが、700–1000/1000では利点が本線側へ移った。1000/1000ではUTFより全車速度と急減速は改善した一方、合流側速度と流出台数が低下した。全交通量・全方式で物理衝突0だった | 一般的優越性や単調な有効範囲は主張せず、300–500を合流側改善が支持された範囲、700–1000を本線保護とのトレードオフ領域として各seed集合に限定して解釈する |
| 2026-11-10 Eval.7・1200/1000 stress test | confirmatory stress | integrated lambda=2はUTF・山下に対し本線側速度を高め、急減速を減らした一方、合流側速度と流出台数が明確に悪化した。全車速度の点推定は両比較で負、物理衝突は全30 runで0だった | 1200/1000はlambda=2の有効域とは扱わず、本線保護の代償が合流側渋滞と処理台数低下に強く出た10-seed飽和stress条件と解釈する |
| 2026-11-11 Eval.7・1200/1000損失正規化 | adaptive development | sqrt-followersは従来sumより全車・合流側速度と流出台数を改善し、本線側低下をmeanより抑えた。meanは処理性能をさらに改善したが本線側負担が大きく、sqrt + half-signedはseed 39で両流入が崩壊した | 次の独立検証候補をsqrt-followersとする。half-signedは不採用、meanは公平性重視の比較対象に留める。同じseedを見ながら選んだため一般的優越性は主張しない |
| 2026-11-01 1秒承諾リース | development | seed 8は一部改善したが、最悪のseed 6は車線端停止117秒のままで、取消は26件増えた。山下方式にも副作用が出た | 承諾信号だけの短時間再利用は採用しない。次は個別承諾ではなく参加車両集合または合流実行可能性の安定化を別実験として設計する |
| 2026-11-01 交渉早期開始 | development | 提案の問題車両73/33/35の車線端停止は解消し、速度・停止・取消も両seedで改善したが、急減速は両seedで増えた | 現時点では採用せず最有力の追加検証候補。急減速の原因を固定条件で追跡した後に独立確認する |
| 2026-11-01 交渉早期開始5-seed検証 | development | 提案は平均速度・停止・流出・取消が改善したが、急減速は全5 seedで増加。山下も平均急減速が増え、既知停止の代わりに別車両の長時間停止が発生した | 10秒前開始はそのまま採用しない。急減速と新規停止の原因を追跡し、経路作成開始と強い速度指令の開始を分離できるか検討する |
| 2026-11-01 交渉開始8秒・9秒探索 | exploratory | 8秒は方式ごとに別seedで大渋滞。9秒参考値は提案の停止を減らしたが急減速が全5 seedで増加した | 単一の開始時間調整は不採用。希望経路の早期準備と強い速度介入を分ける2段階交渉を次に検討する |
| 2026-11-02 2段階合流交渉 | development | 提案は10秒前即時実行より急減速が7.76→4.40秒に減り、早期譲歩の影響を確認した。ただし固定200 m基準1.92秒を上回り、山下は4.04→4.00秒でほぼ不変、車両73も停止した | 事前の急減速条件と既知車両の非再発条件を満たさないため不採用。残る急減速を方式別に分解する |

この表は詳細記録の要約であり、数値の正本ではない。新しい証拠で判断が変わった場合は
過去の結論を上書きせず、新しい実験記録から変更理由をリンクする。

## 未整理範囲

この一覧で現在の形式へ正規化されているのは、2026-10-30以降のdecision-oracle系列と
その後の交通性能試験である。それ以前の結果を修士研究で再利用するときは、Gitに残る
結果コミットとmanifestを再確認し、推測で埋めずに個別の実験記録をバックフィルする。
