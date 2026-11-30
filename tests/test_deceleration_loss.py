import json
import math
import os
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "func"))
import deceleration_loss as loss
import deceleration_prediction as prediction


class DecelerationLossTests(unittest.TestCase):
    def profile(self, speeds):
        return loss.SpeedProfile("v", (0.0, 0.1, 0.2), tuple(speeds))

    def region(self, center_x=40.0):
        return {
            "schema_version": 1,
            "center_x_m": center_x,
            "center_y_m": 0.0,
            "heading_rad": 0.0,
            "longitudinal_radius_m": 200.0,
            "lateral_radius_m": 200.0,
            "horizon_s": 10.0,
        }

    def test_integrates_intermediate_deceleration_not_only_terminal_speed(self):
        reference = self.profile((10, 10, 10))
        slow_middle = self.profile((10, 0, 10))
        self.assertAlmostEqual(loss.distance_loss(reference, slow_middle), 1.0)
        self.assertAlmostEqual(loss.distance_loss(
            reference, slow_middle, loss_mode="terminal-held"), 0.0)

    def test_terminal_held_loss_uses_only_endpoint_on_horizon_scale(self):
        reference = self.profile((10, 10, 10))
        slower = self.profile((9, 9, 9))
        self.assertAlmostEqual(loss.distance_loss(
            reference, slower, loss_mode="terminal-held"), .2)
        with self.assertRaisesRegex(ValueError, "loss mode"):
            loss.distance_loss(reference, slower, loss_mode="unknown")
        decision = loss.time_equivalent_decision(
            {"v": reference}, {"v": slower}, {"v": reference}, {"v": 10},
            request_arrival_s=1, receiver_arrival_s=1,
            loss_mode="terminal-held")
        self.assertEqual(decision["loss_mode"], "terminal-held")

    def test_keeps_signed_speed_gain_visible(self):
        reference = self.profile((5, 5, 5))
        faster = self.profile((6, 6, 6))
        self.assertAlmostEqual(loss.distance_loss(reference, faster), -.2)

    def test_normalized_follower_effect_integrates_signed_relative_speed(self):
        times = tuple(index / 10 for index in range(101))
        accept = loss.SpeedProfile("v", times, (5.0,) * 101)
        reject = loss.SpeedProfile("v", times, (10.0,) * 101)

        effect = loss.normalized_follower_effect(
            accept, reject, 10.0, horizon_s=10.0)

        self.assertAlmostEqual(effect, 0.5)

    def test_normalized_follower_effect_bounds_planner_speed_overshoot(self):
        times = tuple(index / 10 for index in range(101))
        accept = loss.SpeedProfile("v", times, (10.2,) * 101)
        reject = loss.SpeedProfile("v", times, (0.0,) * 101)

        effect = loss.normalized_follower_effect(
            accept, reject, 10.0, horizon_s=10.0)

        self.assertAlmostEqual(effect, -1.0)

    def test_normalized_convex_formula_keeps_vehicle_count_effect(self):
        times = tuple(index / 10 for index in range(101))

        def profile(vehicle_id, speed):
            return loss.SpeedProfile(vehicle_id, times, (speed,) * 101)

        one = loss.normalized_convex_decision(
            {"1": profile("1", 5.0)},
            {"1": profile("1", 10.0)},
            {"1": 10.0},
            request_arrival_s=5.0,
            receiver_arrival_s=5.0,
            convex_lambda=2 / 3,
        )
        two = loss.normalized_convex_decision(
            {"1": profile("1", 5.0), "2": profile("2", 5.0)},
            {"1": profile("1", 10.0), "2": profile("2", 10.0)},
            {"1": 10.0, "2": 10.0},
            request_arrival_s=5.0,
            receiver_arrival_s=5.0,
            convex_lambda=2 / 3,
        )

        self.assertAlmostEqual(one["z_follow"], 0.5 / 40)
        self.assertAlmostEqual(two["z_follow"], 1.0 / 40)
        self.assertAlmostEqual(two["normalized_margin"], 2 * one["normalized_margin"])

    def test_normalized_convex_formula_has_known_bounds_and_weight_ratio(self):
        times = tuple(index / 10 for index in range(101))

        def profiles(speed):
            return {
                str(index): loss.SpeedProfile(
                    str(index), times, (speed,) * 101)
                for index in range(40)
            }

        allowed = {str(index): 10.0 for index in range(40)}
        maximum = loss.normalized_convex_decision(
            profiles(0.0), profiles(10.0), allowed,
            request_arrival_s=10.0,
            receiver_arrival_s=0.0,
            convex_lambda=2 / 3,
        )
        minimum = loss.normalized_convex_decision(
            profiles(10.0), profiles(0.0), allowed,
            request_arrival_s=0.0,
            receiver_arrival_s=10.0,
            convex_lambda=2 / 3,
        )

        self.assertAlmostEqual(maximum["z_time"], 1.0)
        self.assertAlmostEqual(maximum["z_follow"], 1.0)
        self.assertAlmostEqual(maximum["normalized_margin"], 1.0)
        self.assertEqual(maximum["decision"], "reject")
        self.assertAlmostEqual(minimum["normalized_margin"], -1.0)
        self.assertEqual(minimum["decision"], "accept")
        self.assertAlmostEqual(maximum["time_weight"], 1 / 3)
        self.assertAlmostEqual(maximum["follower_weight"], 2 / 3)

    def test_follower_normalization_modes_keep_known_bounds(self):
        times = tuple(index / 10 for index in range(101))

        def profiles(speed):
            return {
                str(index): loss.SpeedProfile(
                    str(index), times, (speed,) * 101)
                for index in range(10)
            }

        allowed = {str(index): 10.0 for index in range(10)}
        expected = {
            "maximum-followers": 10 / 40,
            "sqrt-followers": 10 / math.sqrt(10 * 40),
            "mean-followers": 1.0,
        }
        for mode, z_follow in expected.items():
            with self.subTest(mode=mode):
                result = loss.normalized_convex_decision(
                    profiles(0.0), profiles(10.0), allowed,
                    request_arrival_s=0.0,
                    receiver_arrival_s=0.0,
                    convex_lambda=0.5,
                    follower_normalization=mode,
                )
                self.assertAlmostEqual(result["z_follow"], z_follow)
                self.assertEqual(result["follower_normalization"], mode)
                self.assertEqual(result["follower_count"], 10)

    def test_empty_follower_set_is_neutral_for_all_normalizations(self):
        for mode in loss.FOLLOWER_NORMALIZATIONS:
            with self.subTest(mode=mode):
                result = loss.normalized_convex_decision(
                    {}, {}, {}, request_arrival_s=2.0,
                    receiver_arrival_s=3.0,
                    follower_normalization=mode,
                )
                self.assertEqual(result["z_follow"], 0.0)
                self.assertEqual(result["follower_count"], 0)
                self.assertGreater(result["follower_normalization_divisor"], 0)

    def test_default_lambda_preserves_old_raw_a_plus_2b_threshold(self):
        times = tuple(index / 10 for index in range(101))
        accept = loss.SpeedProfile("v", times, (5.0,) * 101)
        reject = loss.SpeedProfile("v", times, (10.0,) * 101)

        result = loss.normalized_convex_decision(
            {"v": accept}, {"v": reject}, {"v": 10.0},
            request_arrival_s=0.0,
            receiver_arrival_s=5.0,
        )

        # A=-5 s and B=5 s, so old A+2B=5. The normalized score must be
        # the same raw margin multiplied by one positive constant, 1/810.
        self.assertAlmostEqual(result["convex_lambda"], 80 / 81)
        self.assertAlmostEqual(result["normalized_margin"], 5 / 810)
        self.assertEqual(result["decision"], "reject")

    def test_normalized_convex_formula_rejects_invalid_model_inputs(self):
        times = tuple(index / 10 for index in range(101))
        profile = loss.SpeedProfile("v", times, (10.0,) * 101)
        with self.assertRaisesRegex(ValueError, "arrival"):
            loss.normalized_convex_decision(
                {"v": profile}, {"v": profile}, {"v": 10.0},
                request_arrival_s=math.inf, receiver_arrival_s=2.0)
        with self.assertRaisesRegex(ValueError, "lambda"):
            loss.normalized_convex_decision(
                {"v": profile}, {"v": profile}, {"v": 10.0},
                request_arrival_s=1.0, receiver_arrival_s=2.0,
                convex_lambda=2.0)
        with self.assertRaisesRegex(ValueError, "follower normalization"):
            loss.normalized_convex_decision(
                {"v": profile}, {"v": profile}, {"v": 10.0},
                request_arrival_s=1.0, receiver_arrival_s=2.0,
                follower_normalization="unknown")
        too_many = {
            str(index): loss.SpeedProfile(
                str(index), times, (10.0,) * 101)
            for index in range(41)
        }
        with self.assertRaisesRegex(ValueError, "geometric maximum"):
            loss.normalized_convex_decision(
                too_many, too_many,
                {vehicle_id: 10.0 for vehicle_id in too_many},
                request_arrival_s=1.0, receiver_arrival_s=2.0)

    def test_time_half_life_downweights_distant_loss(self):
        reference = self.profile((10, 10, 10))
        slower = self.profile((9, 9, 9))

        weighted = loss.distance_loss(
            reference, slower, time_half_life_s=.1)

        self.assertAlmostEqual(
            weighted, .1 * (2 ** -.5 + 2 ** -1.5))
        self.assertLess(weighted, loss.distance_loss(reference, slower))

    def test_time_half_life_must_be_positive(self):
        with self.assertRaises(ValueError):
            loss.distance_loss(
                self.profile((10, 10, 10)), self.profile((9, 9, 9)),
                time_half_life_s=0)

    def test_margin_uses_reject_minus_accept(self):
        reference = {"v": self.profile((10, 10, 10))}
        accept = {"v": self.profile((9, 9, 9))}
        reject = {"v": self.profile((8, 8, 8))}
        self.assertAlmostEqual(loss.decision_margin(reference, accept, reject)[
            "reject_minus_accept_m"], .2)

    def test_time_equivalent_formula_covers_arrival_loss_tradeoff_and_tie(self):
        reference = {"v": self.profile((10, 10, 10))}
        neutral = {"v": self.profile((10, 10, 10))}
        slow = {"v": self.profile((5, 5, 5))}
        arrival_only = loss.time_equivalent_decision(
            reference, neutral, neutral, {"v": 10},
            request_arrival_s=2, receiver_arrival_s=3)
        self.assertEqual(arrival_only["decision"], "accept")
        self.assertAlmostEqual(arrival_only["final_margin_s"], -1)

        loss_only = loss.time_equivalent_decision(
            reference, neutral, slow, {"v": 10},
            request_arrival_s=2, receiver_arrival_s=2)
        self.assertEqual(loss_only["decision"], "accept")
        tradeoff = loss.time_equivalent_decision(
            reference, slow, neutral, {"v": .1},
            request_arrival_s=1, receiver_arrival_s=2)
        self.assertEqual(tradeoff["decision"], "reject")
        tie = loss.time_equivalent_decision(
            reference, neutral, neutral, {"v": 10},
            request_arrival_s=2, receiver_arrival_s=2)
        self.assertEqual(tie["final_margin_s"], 0)
        self.assertEqual(tie["decision"], "accept")

    def test_predicted_follower_benefit_is_audited_but_not_credited(self):
        reference = {"v": self.profile((10, 10, 10))}
        neutral = {"v": self.profile((10, 10, 10))}
        slow = {"v": self.profile((5, 5, 5))}

        result = loss.time_equivalent_decision(
            reference, neutral, slow, {"v": 10},
            request_arrival_s=2.25, receiver_arrival_s=2.0,
            loss_lambda=2.0)

        self.assertLess(result["loss_margin_s"], 0)
        self.assertEqual(result["effective_loss_margin_s"], 0)
        self.assertLess(result["negative_loss_credit_s"], 0)
        self.assertAlmostEqual(result["final_margin_s"], .25)
        self.assertEqual(result["decision"], "reject")

    def test_observed_rejection_wait_can_reverse_a_repeated_reject(self):
        reference = {"v": self.profile((10, 10, 10))}
        neutral = {"v": self.profile((10, 10, 10))}

        result = loss.time_equivalent_decision(
            reference, neutral, neutral, {"v": 10},
            request_arrival_s=3.0, receiver_arrival_s=2.0,
            rejection_wait_s=1.25)

        self.assertAlmostEqual(result["rejection_wait_credit_s"], 1.25)
        self.assertAlmostEqual(result["final_margin_s"], -.25)
        self.assertEqual(result["decision"], "accept")

    def test_rejection_wait_does_not_override_unreachable_arrival(self):
        reference = {"v": self.profile((10, 10, 10))}
        result = loss.time_equivalent_decision(
            reference, reference, reference, {"v": 10},
            request_arrival_s=math.inf, receiver_arrival_s=2.0,
            rejection_wait_s=10.0)

        self.assertEqual(result["rejection_wait_credit_s"], 0)
        self.assertEqual(result["decision"], "reject")

    def test_request_unreachable_rejects_even_when_both_unreachable(self):
        reference = {"v": self.profile((10, 10, 10))}
        for receiver_arrival in (2, math.inf):
            result = loss.time_equivalent_decision(
                reference, reference, reference, {"v": 10},
                request_arrival_s=math.inf,
                receiver_arrival_s=receiver_arrival)
            self.assertEqual(result["decision"], "reject")
            self.assertFalse(result["request_arrival_reached"])
            self.assertEqual(result["decision_basis"], "unreachable_arrival")

    def test_receiver_unreachable_is_explicit_and_accepts(self):
        reference = {"v": self.profile((10, 10, 10))}
        result = loss.time_equivalent_decision(
            reference, reference, reference, {"v": 10},
            request_arrival_s=2, receiver_arrival_s=math.inf)

        self.assertEqual(result["decision"], "accept")
        self.assertEqual(result["arrival_status"], "receiver_unreached")
        self.assertTrue(result["request_arrival_reached"])
        self.assertFalse(result["receiver_arrival_reached"])

    def test_invalid_allowed_speed_is_unsupported(self):
        reference = {"v": self.profile((10, 10, 10))}
        for value in (0, math.nan):
            with self.assertRaises(ValueError):
                loss.time_equivalent_decision(
                    reference, reference, reference, {"v": value},
                    request_arrival_s=1, receiver_arrival_s=2)
        with self.assertRaises(ValueError):
            loss.time_equivalent_decision(
                reference, reference, reference, {},
                request_arrival_s=1, receiver_arrival_s=2)

    def test_same_distance_loss_depends_on_car_or_bus_allowed_speed(self):
        reference = {"v": self.profile((10, 10, 10))}
        slow = {"v": self.profile((5, 5, 5))}
        car = loss.time_equivalent_decision(
            reference, slow, reference, {"v": 10},
            request_arrival_s=1, receiver_arrival_s=1)
        bus = loss.time_equivalent_decision(
            reference, slow, reference, {"v": 5},
            request_arrival_s=1, receiver_arrival_s=1)
        self.assertAlmostEqual(
            bus["accept_time_equivalent_loss_s"],
            car["accept_time_equivalent_loss_s"] * 2)

    def test_shadow_does_not_mutate_live_paths_or_decision_state(self):
        def path(veh, kind, speeds):
            return NS(vehID=veh, type=kind, pathID=veh + "_path",
                      t=[0.0, 5.0, 10.0], s_d=speeds,
                      x=[0.0, 40.0, 80.0], y=[0.0, 0.0, 0.0],
                      allowed_speed_mps=10.0)
        sender_planned = path("a", "planned", [8, 8, 8])
        desired = path("a", "desired", [13, 13, 13])
        receiver_planned = path("b", "planned", [8, 8, 8])
        alternative = path("b", "alter", [8, 8, 8])
        receiver = NS(id="b", plannedPath=receiver_planned,
                      receivedPaths=[sender_planned], status="free")
        prediction.configure("shadow")
        before = (list(receiver_planned.s_d), list(desired.s_d), receiver.status)
        record = prediction.record_shadow(
            receiver, desired, alternative, 0.0, self.region())
        self.assertEqual(record["status"], "evaluated")
        self.assertEqual(before, (receiver_planned.s_d, desired.s_d, receiver.status))
        prediction.configure("off")

    def test_shadow_uses_newest_sender_planned_packet(self):
        def path(veh, kind, times, speeds, name):
            return NS(vehID=veh, type=kind, pathID=name, t=times, s_d=speeds,
                      x=[8 * time for time in times], y=[0.0 for _ in times],
                      allowed_speed_mps=10.0)
        old = path("a", "planned", [0.0, 5.0, 10.0], [1, 1, 1], "old")
        new = path("a", "planned", [1.0, 6.0, 11.0], [8, 8, 8], "new")
        desired = path("a", "desired", [1.0, 6.0, 11.0], [9, 9, 9], "desired")
        planned = path("b", "planned", [1.0, 6.0, 11.0], [8, 8, 8], "planned")
        alternative = path("b", "alter", [1.0, 6.0, 11.0], [6, 6, 6], "alter")
        receiver = NS(id="b", plannedPath=planned, receivedPaths=[old, new])
        prediction.configure("shadow")
        record = prediction.record_shadow(
            receiver, desired, alternative, 1.0, self.region())
        self.assertEqual(record["status"], "evaluated")
        prediction.configure("off")

    def test_synthetic_lane_closure_stone_is_not_a_follower_candidate(self):
        stone = NS(
            vehID="stone", type="planned", pathID="stone",
            t=[0.0, 5.0, 10.0], s_d=[0.0, 0.0, 0.0],
            x=[300.0, 300.0, 300.0], y=[0.0, 0.0, 0.0],
        )
        receiver = NS(receivedPaths=[stone])

        self.assertEqual(prediction._latest_planned(receiver), {})

    def test_shadow_propagates_lead_deceleration_to_a_follower(self):
        def path(veh, kind, x0, speeds):
            times = [0.0, 5.0, 10.0]
            return NS(vehID=veh, type=kind, pathID=veh + kind,
                      t=times, s_d=speeds,
                      x=[x0 + 8 * time for time in times], y=[0.0] * 3,
                      allowed_speed_mps=10.0)
        sender_planned = path("a", "planned", 20, [8, 8, 8])
        desired = path("a", "desired", 20, [8, 8, 8])
        receiver_planned = path("b", "planned", 10, [8, 8, 8])
        alternative = path("b", "alter", 10, [0, 0, 0])
        follower = path("c", "planned", 0, [8, 8, 8])
        receiver = NS(id="b", plannedPath=receiver_planned,
                      receivedPaths=[sender_planned, follower])
        result = prediction.evaluate(
            receiver, desired, alternative, 0.0, self.region())
        self.assertEqual(result["follower_count"], 1)
        self.assertIn("c", result["vehicle_ids"])
        self.assertEqual(result["replan_interval_s"], 1.0)
        self.assertEqual(result["follower_replans"], 10)
        self.assertEqual(result["follower_vehicle_ids"], ["c"])
        self.assertEqual(
            result["excluded_follower_vehicle_ids"], ["a", "b"])
        self.assertEqual(set(result["follower_effects"]), {"c"})

    def test_negotiating_actors_are_excluded_from_loss_but_follower_is_included(self):
        def path(veh, kind, x0, speeds):
            times = [0.0, 5.0, 10.0]
            return NS(vehID=veh, type=kind, pathID=veh + kind,
                      t=times, s_d=speeds,
                      x=[x0 + 8 * time for time in times], y=[0.0] * 3,
                      yaw=[0.0] * 3, allowed_speed_mps=10.0)

        sender_planned = path("a", "planned", 20, [8, 8, 8])
        desired = path("a", "desired", 20, [0, 0, 0])
        receiver_planned = path("b", "planned", 100, [8, 8, 8])
        alternative = path("b", "alter", 100, [0, 0, 0])
        follower = path("c", "planned", 0, [8, 8, 8])
        receiver = NS(id="b", plannedPath=receiver_planned,
                      receivedPaths=[sender_planned, follower])

        result = prediction.evaluate(
            receiver, desired, alternative, 0.0, self.region())

        self.assertEqual(result["follower_vehicle_ids"], ["c"])
        self.assertEqual(
            result["excluded_follower_vehicle_ids"], ["a", "b"])
        self.assertEqual(set(result["follower_effects"]), {"c"})
        self.assertNotEqual(result["follower_effects"]["c"], 0.0)

    def test_counterfactuals_compare_union_of_different_follower_sets(self):
        def path(veh, kind, lane, y, lane_position, speeds):
            times = [0.0, 5.0, 10.0]
            return NS(
                vehID=veh, type=kind, pathID=veh + kind + lane,
                t=times, s_d=speeds,
                x=[20.0 + 8 * time for time in times], y=[y] * 3,
                yaw=[0.0] * 3, lane_id=lane,
                lane_position=lane_position, allowed_speed_mps=10.0)

        sender_planned = path(
            "a", "planned", "main_0", 0.0, 20.0, [8, 8, 8])
        desired = path(
            "a", "desired", "detour_0", 10.0, 20.0, [8, 8, 8])
        receiver_planned = path(
            "b", "planned", "receiver_0", 100.0, 20.0, [8, 8, 8])
        alternative = path(
            "b", "alter", "receiver_alt_0", 110.0, 20.0, [8, 8, 8])
        reject_only = path(
            "c", "planned", "main_0", 0.0, 0.0, [8, 8, 8])
        accept_only = path(
            "d", "planned", "detour_0", 10.0, 0.0, [8, 8, 8])
        receiver = NS(
            id="b", plannedPath=receiver_planned,
            receivedPaths=[sender_planned, reject_only, accept_only])

        result = prediction.evaluate(
            receiver, desired, alternative, 0.0, self.region(60.0))

        self.assertEqual(result["accept_follower_ids"], ["d"])
        self.assertEqual(result["reject_follower_ids"], ["c"])
        self.assertEqual(result["union_follower_ids"], ["c", "d"])
        self.assertEqual(result["vehicle_ids"], ["a", "b", "c", "d"])
        self.assertEqual(result["follower_count"], 2)

    def test_stationary_path_uses_mcm_yaw_for_same_lane_follower(self):
        def path(veh, x, lane):
            return NS(vehID=veh, type="planned", pathID=veh + "path",
                      t=[0.0, 5.0, 10.0], s_d=[0.0, 0.0, 0.0],
                      x=[x, x, x], y=[0.0, 0.0, 0.0],
                      yaw=[0.0, 0.0, 0.0], lane_id=lane)
        leader = path("a", 10.0, "left_0")
        follower = path("b", 0.0, "left_0")

        found = prediction._followers(
            "a", leader, {"b": follower}, 0.0, {"a"})

        self.assertEqual([entry[0] for entry in found], ["b"])

    def test_adjacent_parallel_lane_is_not_a_follower(self):
        def path(veh, x, lane, y):
            return NS(vehID=veh, type="planned", pathID=veh + "path",
                      t=[0.0, 5.0, 10.0], s_d=[8.0, 8.0, 8.0],
                      x=[x, x + 40.0, x + 80.0], y=[y, y, y],
                      yaw=[0.0, 0.0, 0.0], lane_id=lane)
        leader = path("a", 10.0, "main_0", 0.0)
        adjacent = path("b", 0.0, "main_1", 3.2)

        self.assertEqual(prediction._followers(
            "a", leader, {"b": adjacent}, 0.0, {"a"}), [])

    def test_curved_same_lane_uses_lane_progress_not_tangent_projection(self):
        leader = NS(vehID="a", type="planned", pathID="apath",
                    t=[0.0, 5.0, 10.0], s_d=[5.0, 5.0, 5.0],
                    x=[10.0, 10.0, 10.0], y=[0.0, 25.0, 50.0],
                    yaw=[math.pi / 2] * 3, lane_id=":turn_0",
                    lane_position=20.0)
        follower = NS(vehID="b", type="planned", pathID="bpath",
                      t=[0.0, 5.0, 10.0], s_d=[5.0, 5.0, 5.0],
                      x=[0.0, 10.0, 10.0], y=[0.0, 15.0, 40.0],
                      yaw=[0.0, math.pi / 2, math.pi / 2],
                      lane_id=":turn_0", lane_position=10.0)

        found = prediction._followers(
            "a", leader, {"b": follower}, 0.0, {"a"})

        self.assertEqual([entry[0] for entry in found], ["b"])

    def test_different_lanes_that_share_downstream_path_are_merge_followers(self):
        leader = NS(vehID="a", type="planned", pathID="apath",
                    t=[0.0, 5.0, 10.0], s_d=[8.0, 8.0, 8.0],
                    x=[0.0, 40.0, 80.0], y=[0.0, 0.0, 0.0],
                    yaw=[0.0, 0.0, 0.0], lane_id="main_0")
        merging = NS(vehID="b", type="planned", pathID="bpath",
                     t=[0.0, 5.0, 10.0], s_d=[8.0, 8.0, 8.0],
                     x=[-10.0, 40.0, 80.0], y=[3.2, 0.0, 0.0],
                     yaw=[0.0, 0.0, 0.0], lane_id="ramp_0")

        found = prediction._followers(
            "a", leader, {"b": merging}, 0.0, {"a"})

        self.assertEqual([entry[0] for entry in found], ["b"])

    def test_perpendicular_crossing_path_is_not_a_merge_follower(self):
        leader = NS(vehID="a", type="planned", pathID="apath",
                    t=[0.0, 5.0, 10.0], s_d=[8.0, 8.0, 8.0],
                    x=[0.0, 40.0, 80.0], y=[0.0, 0.0, 0.0],
                    yaw=[0.0, 0.0, 0.0], lane_id="eastbound_0")
        crossing = NS(vehID="b", type="planned", pathID="bpath",
                      t=[0.0, 5.0, 10.0], s_d=[8.0, 8.0, 8.0],
                      x=[40.0, 40.0, 40.0], y=[-40.0, 0.0, 40.0],
                      yaw=[math.pi / 2] * 3, lane_id="northbound_0")

        self.assertEqual(prediction._followers(
            "a", leader, {"b": crossing}, 0.0, {"a"}), [])

    def test_prediction_records_selected_convex_lambda(self):
        def path(veh, kind, x0, speeds):
            times = [0.0, 5.0, 10.0]
            return NS(vehID=veh, type=kind, pathID=veh + kind,
                      t=times, s_d=speeds,
                      x=[x0 + 8 * time for time in times], y=[0.0] * 3,
                      allowed_speed_mps=10.0)
        receiver = NS(
            id="b", plannedPath=path("b", "planned", 10, [8, 8, 8]),
            receivedPaths=[path("a", "planned", 20, [8, 8, 8])])

        with (patch.object(prediction, "CONVEX_LAMBDA", 0.25),
              patch.object(
                  prediction, "FOLLOWER_NORMALIZATION", "sqrt-followers")):
            result = prediction.evaluate(
                receiver, path("a", "desired", 20, [10, 10, 10]),
                path("b", "alter", 10, [6, 6, 6]), 0.0,
                self.region(60.0))

        self.assertEqual(result["convex_lambda"], 0.25)
        self.assertEqual(result["time_weight"], 0.75)
        self.assertEqual(result["follower_normalization"], "sqrt-followers")

    def test_idm_follower_uses_transmitted_vehicle_limits(self):
        times = tuple(index / 10 for index in range(101))
        base = loss.SpeedProfile("bus", times, (10.0,) * 101)
        leader = loss.SpeedProfile("lead", times, (5.0,) * 101)
        follower_path = NS(
            s_d=[10.0] * 101,
            allowed_speed_mps=11.11,
            maximum_acceleration_mps2=1.0,
            comfortable_deceleration_mps2=3.0,
            headway_s=1.5,
            minimum_gap_m=5.0,
        )

        with patch.object(prediction, "FOLLOWER_MODEL", "idm"):
            result = prediction._propagate_follower(
                "bus", base, leader, 35.0, follower_path)

        changes = [
            after - before
            for before, after in zip(result.speeds, result.speeds[1:])
        ]
        self.assertLess(result.speeds[-1], result.speeds[0])
        self.assertGreaterEqual(min(changes), -0.300001)
        self.assertLessEqual(max(changes), 0.100001)

    def test_legacy_follower_preserves_fixed_deceleration(self):
        times = tuple(index / 10 for index in range(101))
        base = loss.SpeedProfile("bus", times, (10.0,) * 101)
        leader = loss.SpeedProfile("lead", times, (0.0,) * 101)
        follower_path = NS(
            s_d=[10.0] * 101,
            allowed_speed_mps=11.11,
            maximum_acceleration_mps2=1.0,
            comfortable_deceleration_mps2=3.0,
            headway_s=1.5,
            minimum_gap_m=5.0,
        )

        with patch.object(prediction, "FOLLOWER_MODEL", "legacy-gap"):
            result = prediction._propagate_follower(
                "bus", base, leader, 5.0, follower_path)

        self.assertAlmostEqual(result.speeds[1], 9.5)

    def test_active_decision_is_available_only_in_active_mode(self):
        def path(veh, kind, speeds):
            return NS(vehID=veh, type=kind, pathID=veh + kind,
                      t=[0.0, 5.0, 10.0], s_d=speeds,
                      x=[0.0, 40.0, 80.0], y=[0.0, 0.0, 0.0],
                      allowed_speed_mps=10.0)
        sender = path("a", "planned", [8, 8, 8])
        desired = path("a", "desired", [13, 13, 13])
        planned = path("b", "planned", [8, 8, 8])
        alternative = path("b", "alter", [8, 8, 8])
        receiver = NS(id="b", plannedPath=planned, receivedPaths=[sender])
        with patch.object(prediction, "FOLLOWER_COUNT_HISTOGRAM", Counter()):
            prediction.configure("active")
            self.assertTrue(prediction.active_decision(
                receiver, desired, alternative, 0.0, self.region()))
            self.assertEqual(prediction.FOLLOWER_COUNT_HISTOGRAM, {0: 1})
        prediction.configure("off")
        self.assertIsNone(prediction.active_decision(
            receiver, desired, alternative, 0.0, self.region()))

    def test_audit_writes_full_follower_count_histogram(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "deceleration-audit.json"
            with (patch.dict(
                    os.environ,
                    {"MCS_DECELERATION_AUDIT": str(destination)}),
                  patch.object(
                      prediction, "FOLLOWER_COUNT_HISTOGRAM",
                      Counter({0: 2, 17: 3, 40: 1}))):
                prediction._write_audit()

            audit = json.loads(destination.read_text())

        self.assertEqual(
            audit["follower_count_histogram"],
            {"0": 2, "17": 3, "40": 1})

    def test_histogram_covers_evaluations_beyond_record_cap(self):
        receiver = NS(id="receiver")
        desired = NS(vehID="sender", pathID="desired")
        alternative = NS(pathID="alternative")
        result = {"decision": "accept", "follower_count": 17}
        with (patch.object(prediction, "COUNTS", Counter()),
              patch.object(prediction, "FOLLOWER_COUNT_HISTOGRAM", Counter()),
              patch.object(prediction, "RECORDS", []),
              patch.object(
                  prediction, "_evaluate_detail",
                  return_value=(result, {}, {}))):
            prediction.configure("shadow")
            for index in range(503):
                prediction._record_evaluation(
                    receiver, desired, alternative, float(index), {}, "shadow")

            self.assertEqual(len(prediction.RECORDS), 500)
            self.assertEqual(prediction.FOLLOWER_COUNT_HISTOGRAM, {17: 503})
            self.assertEqual(prediction.COUNTS["shadow_evaluations"], 503)
        prediction.configure("off")

    def test_active_decision_locks_only_the_same_desired_path_for_one_second(self):
        def path(veh, kind, name, speeds):
            return NS(vehID=veh, type=kind, pathID=name,
                      t=[0.0, 5.0, 10.0], s_d=speeds,
                      x=[0.0, 40.0, 80.0], y=[0.0, 0.0, 0.0],
                      allowed_speed_mps=10.0)
        sender = path("a", "planned", "a_planned", [8, 8, 8])
        desired = path("a", "desired", "a_desired_1", [13, 13, 13])
        planned = path("b", "planned", "b_planned", [8, 8, 8])
        alternative = path("b", "alter", "b_alter", [8, 8, 8])
        receiver = NS(id="b", plannedPath=planned, receivedPaths=[sender])
        prediction.configure("active")
        prediction.active_decision(
            receiver, desired, alternative, 0.0, self.region())
        self.assertTrue(prediction.active_decision_is_locked(receiver, desired, 0.9))
        self.assertFalse(prediction.active_decision_is_locked(receiver, desired, 1.0))
        newer_desired = path("a", "desired", "a_desired_2", [13, 13, 13])
        self.assertFalse(prediction.active_decision_is_locked(receiver, newer_desired, 0.1))
        prediction.configure("off")

if __name__ == "__main__":
    unittest.main()
