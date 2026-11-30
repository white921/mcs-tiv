"""Pure, unit-safe loss calculations for deceleration-propagation studies.

The functions in this module deliberately do not know about TraCI.  Keeping
them pure prevents an evaluation of a counterfactual from changing a live
simulation and makes the 0.1-second integration convention testable.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Mapping, Sequence


# With Z_time=A/10 and Z_follow=B/(10*40), this value makes the
# normalized convex score exactly (A + 2B) / 810. It therefore preserves the
# zero threshold of the former raw-term coefficient ratio 1:2.
DEFAULT_CONVEX_LAMBDA = 80 / 81
FOLLOWER_NORMALIZATIONS = (
    "maximum-followers",
    "sqrt-followers",
    "mean-followers",
)


@dataclass(frozen=True)
class SpeedProfile:
    """Absolute-time speed samples for one vehicle."""

    vehicle_id: str
    times: tuple[float, ...]
    speeds: tuple[float, ...]

    def __post_init__(self):
        if len(self.times) != len(self.speeds) or len(self.times) < 2:
            raise ValueError("a profile needs matching time and speed samples")
        if any(right <= left for left, right in zip(self.times, self.times[1:])):
            raise ValueError("profile times must be strictly increasing")


def distance_loss(reference: SpeedProfile, case: SpeedProfile, *,
                  time_half_life_s: float | None = None,
                  loss_mode: str = "integrated") -> float:
    """Measure ``reference speed - case speed`` on one common horizon.

    ``integrated`` uses every interval. ``terminal-held`` is an ablation that
    samples only the endpoint deficit and holds it across the horizon so the
    result remains a signed distance in metres. Negative values are retained.
    """
    if reference.vehicle_id != case.vehicle_id:
        raise ValueError("cannot compare profiles for different vehicles")
    if reference.times != case.times:
        raise ValueError("comparison profiles must use the same time grid")
    if loss_mode not in ("integrated", "terminal-held"):
        raise ValueError("loss mode must be integrated or terminal-held")
    if time_half_life_s is not None and time_half_life_s <= 0:
        raise ValueError("time half-life must be positive")
    if loss_mode == "terminal-held":
        if time_half_life_s is not None:
            raise ValueError("terminal-held loss does not support time weighting")
        return ((reference.speeds[-1] - case.speeds[-1]) *
                (reference.times[-1] - reference.times[0]))
    start = reference.times[0]
    total = 0.0
    for index in range(len(reference.times) - 1):
        left, right = reference.times[index:index + 2]
        elapsed = (left + right) / 2 - start
        weight = (1.0 if time_half_life_s is None else
                  2 ** (-elapsed / time_half_life_s))
        total += (
            (reference.speeds[index] - case.speeds[index])
            + (reference.speeds[index + 1] - case.speeds[index + 1])
        ) * (right - left) * weight / 2
    return total


def total_loss(reference: Mapping[str, SpeedProfile],
               case: Mapping[str, SpeedProfile], *,
               time_half_life_s: float | None = None,
               loss_mode: str = "integrated") -> float:
    """Sum signed distance losses over the same explicitly selected vehicles."""
    if set(reference) != set(case):
        raise ValueError("reference and case must cover identical vehicle IDs")
    return sum(distance_loss(
        reference[vehicle_id], case[vehicle_id],
        time_half_life_s=time_half_life_s, loss_mode=loss_mode)
               for vehicle_id in sorted(reference))


def decision_margin(reference: Mapping[str, SpeedProfile],
                    accept: Mapping[str, SpeedProfile],
                    reject: Mapping[str, SpeedProfile], *,
                    time_half_life_s: float | None = None,
                    loss_mode: str = "integrated") -> dict:
    """Return losses and the documented ``L_reject - L_accept`` margin."""
    accept_loss = total_loss(
        reference, accept, time_half_life_s=time_half_life_s,
        loss_mode=loss_mode)
    reject_loss = total_loss(
        reference, reject, time_half_life_s=time_half_life_s,
        loss_mode=loss_mode)
    return {"accept_loss_m": accept_loss, "reject_loss_m": reject_loss,
            "reject_minus_accept_m": reject_loss - accept_loss}


def distance_losses(reference: Mapping[str, SpeedProfile],
                    case: Mapping[str, SpeedProfile], *,
                    time_half_life_s: float | None = None,
                    loss_mode: str = "integrated") -> dict[str, float]:
    """Return each vehicle's signed distance loss in metres."""
    if set(reference) != set(case):
        raise ValueError("reference and case must cover identical vehicle IDs")
    return {
        vehicle_id: distance_loss(
            reference[vehicle_id], case[vehicle_id],
            time_half_life_s=time_half_life_s, loss_mode=loss_mode)
        for vehicle_id in sorted(reference)
    }


def time_equivalent_decision(
    reference: Mapping[str, SpeedProfile],
    accept: Mapping[str, SpeedProfile],
    reject: Mapping[str, SpeedProfile],
    allowed_speeds: Mapping[str, float], *,
    request_arrival_s: float,
    receiver_arrival_s: float,
    loss_lambda: float = 1.0,
    rejection_wait_s: float = 0.0,
    time_half_life_s: float | None = None,
    loss_mode: str = "integrated",
) -> dict:
    """Compare Accept and Reject on one time-equivalent scale.

    ``M = (t_request - t_receiver) + lambda *
    max(loss_accept_seconds - loss_reject_seconds, 0) - rejection_wait``.
    ``M <= 0`` accepts.  The observed wait term only applies when both actors
    can reach the conflict point.  The signed predicted loss margin is still
    returned for diagnostics, but an uncertain predicted follower benefit
    cannot overturn an arrival-time preference for Reject.
    Distance losses are converted with each vehicle's positive finite allowed
    speed, never its instantaneous speed.
    """
    if not math.isfinite(loss_lambda) or loss_lambda < 0:
        raise ValueError("loss lambda must be finite and non-negative")
    rejection_wait_s = float(rejection_wait_s)
    if not math.isfinite(rejection_wait_s) or rejection_wait_s < 0:
        raise ValueError("rejection wait must be finite and non-negative")
    vehicle_ids = set(reference)
    if vehicle_ids != set(accept) or vehicle_ids != set(reject):
        raise ValueError("reference, accept and reject must cover identical vehicle IDs")
    if vehicle_ids != set(allowed_speeds):
        raise ValueError("allowed speeds must cover identical vehicle IDs")

    accept_by_vehicle = distance_losses(
        reference, accept, time_half_life_s=time_half_life_s,
        loss_mode=loss_mode)
    reject_by_vehicle = distance_losses(
        reference, reject, time_half_life_s=time_half_life_s,
        loss_mode=loss_mode)
    details = {}
    accept_loss_s = 0.0
    reject_loss_s = 0.0
    for vehicle_id in sorted(vehicle_ids):
        speed = float(allowed_speeds[vehicle_id])
        if not math.isfinite(speed) or speed <= 0:
            raise ValueError(
                f"allowed speed must be positive and finite for vehicle {vehicle_id}")
        accept_seconds = accept_by_vehicle[vehicle_id] / speed
        reject_seconds = reject_by_vehicle[vehicle_id] / speed
        accept_loss_s += accept_seconds
        reject_loss_s += reject_seconds
        details[vehicle_id] = {
            "allowed_speed_mps": speed,
            "accept_loss_m": accept_by_vehicle[vehicle_id],
            "reject_loss_m": reject_by_vehicle[vehicle_id],
            "accept_loss_s": accept_seconds,
            "reject_loss_s": reject_seconds,
        }

    distance = decision_margin(
        reference, accept, reject, time_half_life_s=time_half_life_s,
        loss_mode=loss_mode)
    request_arrival_s = float(request_arrival_s)
    receiver_arrival_s = float(receiver_arrival_s)
    loss_margin_s = accept_loss_s - reject_loss_s
    effective_loss_margin_s = max(loss_margin_s, 0.0)
    weighted_loss_margin_s = loss_lambda * effective_loss_margin_s
    rejection_wait_credit_s = 0.0
    request_reached = math.isfinite(request_arrival_s)
    receiver_reached = math.isfinite(receiver_arrival_s)
    if (not request_reached and request_arrival_s > 0 and
            not receiver_reached and receiver_arrival_s > 0):
        arrival_status = "both_unreached"
        decision_basis = "unreachable_arrival"
        arrival_margin_s = math.inf
        final_margin_s = math.inf
        decision = "reject"
    elif math.isinf(request_arrival_s) and request_arrival_s > 0:
        arrival_status = "request_unreached"
        decision_basis = "unreachable_arrival"
        arrival_margin_s = math.inf
        final_margin_s = math.inf
        decision = "reject"
    elif math.isinf(receiver_arrival_s) and receiver_arrival_s > 0:
        arrival_status = "receiver_unreached"
        decision_basis = "unreachable_arrival"
        arrival_margin_s = -math.inf
        final_margin_s = -math.inf
        decision = "accept"
    elif not (math.isfinite(request_arrival_s) and
              math.isfinite(receiver_arrival_s)):
        raise ValueError("arrival delays must be finite or positive infinity")
    else:
        arrival_status = "both_reached"
        decision_basis = "combined_margin"
        arrival_margin_s = request_arrival_s - receiver_arrival_s
        rejection_wait_credit_s = rejection_wait_s
        final_margin_s = (
            arrival_margin_s + weighted_loss_margin_s - rejection_wait_credit_s)
        decision = "accept" if final_margin_s <= 0 else "reject"
    return {
        **distance,
        "request_arrival_s": request_arrival_s,
        "receiver_arrival_s": receiver_arrival_s,
        "request_arrival_reached": request_reached,
        "receiver_arrival_reached": receiver_reached,
        "arrival_status": arrival_status,
        "decision_basis": decision_basis,
        "arrival_margin_s": arrival_margin_s,
        "accept_time_equivalent_loss_s": accept_loss_s,
        "reject_time_equivalent_loss_s": reject_loss_s,
        "loss_margin_s": loss_margin_s,
        "effective_loss_margin_s": effective_loss_margin_s,
        "negative_loss_credit_s": min(loss_margin_s, 0.0),
        "loss_lambda": loss_lambda,
        "loss_mode": loss_mode,
        "weighted_loss_margin_s": weighted_loss_margin_s,
        "rejection_wait_s": rejection_wait_s,
        "rejection_wait_credit_s": rejection_wait_credit_s,
        "final_margin_s": final_margin_s,
        "vehicle_loss_details": details,
        "decision": decision,
    }


def normalized_follower_effect(
    accept: SpeedProfile,
    reject: SpeedProfile,
    allowed_speed_mps: float,
    *,
    horizon_s: float,
) -> float:
    """Return one follower's signed Accept effect in ``[-1, 1]``.

    Positive values mean Reject preserves more speed than Accept and therefore
    push the decision toward Reject. Negative values mean Accept benefits the
    follower. The fixed allowed speed and prediction horizon make the integral
    dimensionless without discarding the number of affected vehicles.
    """
    if accept.vehicle_id != reject.vehicle_id:
        raise ValueError("cannot compare profiles for different vehicles")
    if accept.times != reject.times:
        raise ValueError("comparison profiles must use the same time grid")
    allowed_speed_mps = float(allowed_speed_mps)
    horizon_s = float(horizon_s)
    if not math.isfinite(allowed_speed_mps) or allowed_speed_mps <= 0:
        raise ValueError("allowed speed must be positive and finite")
    if not math.isfinite(horizon_s) or horizon_s <= 0:
        raise ValueError("prediction horizon must be positive and finite")
    profile_horizon = accept.times[-1] - accept.times[0]
    if not math.isclose(profile_horizon, horizon_s, abs_tol=1e-6):
        raise ValueError("speed profile must cover the full prediction horizon")
    combined_speeds = (*accept.speeds, *reject.speeds)
    if any(not math.isfinite(speed) for speed in combined_speeds):
        raise ValueError("predicted speeds must be finite")

    # The legal speed interval is part of the normalization definition. MCM
    # trajectories can overshoot their limit by a few centimetres per second
    # through planner discretization; using the bounded physical speed keeps
    # I_i in [-1, 1] without introducing an empirical tolerance parameter.
    bounded_accept = SpeedProfile(
        accept.vehicle_id,
        accept.times,
        tuple(min(allowed_speed_mps, max(0.0, speed))
              for speed in accept.speeds),
    )
    bounded_reject = SpeedProfile(
        reject.vehicle_id,
        reject.times,
        tuple(min(allowed_speed_mps, max(0.0, speed))
              for speed in reject.speeds),
    )
    effect = (distance_loss(bounded_reject, bounded_accept)
              / (allowed_speed_mps * horizon_s))
    if not -1.0 - 1e-9 <= effect <= 1.0 + 1e-9:
        raise ValueError("normalized follower effect lies outside [-1, 1]")
    return max(-1.0, min(1.0, effect))


def normalized_convex_decision(
    accept: Mapping[str, SpeedProfile],
    reject: Mapping[str, SpeedProfile],
    allowed_speeds: Mapping[str, float],
    *,
    request_arrival_s: float,
    receiver_arrival_s: float,
    convex_lambda: float = DEFAULT_CONVEX_LAMBDA,
    horizon_s: float = 10.0,
    maximum_followers: int = 40,
    follower_normalization: str = "maximum-followers",
) -> dict:
    """Combine normalized arrival priority and total follower impact.

    ``Z_time = (t_request - t_receiver) / T_pred`` and
    ``Z_follow`` is the signed follower-effect sum divided by either ``N_max``,
    ``sqrt(n * N_max)``, or ``n``.  Every mode remains in ``[-1, 1]`` when
    ``n <= N_max``.  The final score is the convex combination
    ``M = (1-lambda) Z_time + lambda Z_follow`` and ``M <= 0`` accepts.
    """
    vehicle_ids = set(accept)
    if vehicle_ids != set(reject) or vehicle_ids != set(allowed_speeds):
        raise ValueError(
            "accept, reject and allowed speeds must cover identical vehicle IDs")
    if isinstance(maximum_followers, bool) or not isinstance(maximum_followers, int):
        raise ValueError("maximum followers must be an integer")
    if maximum_followers <= 0:
        raise ValueError("maximum followers must be positive")
    if len(vehicle_ids) > maximum_followers:
        raise ValueError("follower count exceeds the geometric maximum")
    if follower_normalization not in FOLLOWER_NORMALIZATIONS:
        raise ValueError(
            "follower normalization must be one of "
            + ", ".join(FOLLOWER_NORMALIZATIONS))
    horizon_s = float(horizon_s)
    convex_lambda = float(convex_lambda)
    request_arrival_s = float(request_arrival_s)
    receiver_arrival_s = float(receiver_arrival_s)
    if not math.isfinite(horizon_s) or horizon_s <= 0:
        raise ValueError("prediction horizon must be positive and finite")
    if not math.isfinite(convex_lambda) or not 0 <= convex_lambda <= 1:
        raise ValueError("convex lambda must lie in [0, 1]")
    for name, value in (
        ("request", request_arrival_s),
        ("receiver", receiver_arrival_s),
    ):
        if not math.isfinite(value) or not 0 <= value <= horizon_s + 1e-6:
            raise ValueError(
                f"{name} arrival must be finite and within the prediction horizon")

    effects = {
        vehicle_id: normalized_follower_effect(
            accept[vehicle_id], reject[vehicle_id],
            allowed_speeds[vehicle_id], horizon_s=horizon_s)
        for vehicle_id in sorted(vehicle_ids)
    }
    z_time = (request_arrival_s - receiver_arrival_s) / horizon_s
    follower_count = len(effects)
    if follower_normalization == "maximum-followers":
        follower_divisor = float(maximum_followers)
    elif follower_normalization == "sqrt-followers":
        follower_divisor = (
            math.sqrt(follower_count * maximum_followers)
            if follower_count else 1.0)
    else:
        follower_divisor = float(follower_count or 1)
    z_follow = sum(effects.values()) / follower_divisor
    score = (1.0 - convex_lambda) * z_time + convex_lambda * z_follow
    if not all(-1.0 - 1e-9 <= value <= 1.0 + 1e-9
               for value in (z_time, z_follow, score)):
        raise ValueError("normalized decision score lies outside [-1, 1]")
    return {
        "request_arrival_s": request_arrival_s,
        "receiver_arrival_s": receiver_arrival_s,
        "prediction_horizon_s": horizon_s,
        "z_time": max(-1.0, min(1.0, z_time)),
        "follower_effects": effects,
        "follower_effect_sum": sum(effects.values()),
        "follower_count": follower_count,
        "maximum_followers": maximum_followers,
        "follower_normalization": follower_normalization,
        "follower_normalization_divisor": follower_divisor,
        "z_follow": max(-1.0, min(1.0, z_follow)),
        "convex_lambda": convex_lambda,
        "time_weight": 1.0 - convex_lambda,
        "follower_weight": convex_lambda,
        "normalized_margin": max(-1.0, min(1.0, score)),
        "decision": "accept" if score <= 0 else "reject",
    }
