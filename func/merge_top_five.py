"""Ranked Eval.7 offers. Votes use the same received MCM frame for all options."""
import copy
import os
from time import perf_counter_ns

import deceleration_prediction as prediction
import diagnostic_trace

ENABLED = os.environ.get("MCS_MERGE_TOP_FIVE") == "1"
LIMIT = 5


def ranked(paths):
    # The legacy minimum-cost selector prefers the last path in a cost tie.
    return sorted(reversed(paths), key=lambda p: p.cf)[:LIMIT]


def start_offers(vehicle, candidates):
    vehicle.pathID += 1
    group = f"{vehicle.id}_{vehicle.pathID}"
    vehicle.desiredPaths = ranked([p for p in candidates if p.isLaneChange])
    for rank, path in enumerate(vehicle.desiredPaths, 1):
        path.pathID = group if rank == 1 else f"{group}~{rank}"
        path.vehID = vehicle.id
        path.type = "desired"
        path.offer_rank = rank
        path.offer_state = "open"


def prepare_sender(vehicle):
    for path in vehicle.desiredPaths:
        collisions, _ = vehicle.checkPathCollision(path, vehicle.receivedPaths, s_type="planned")
        if not collisions:
            path.negotiationID = []
            path.type = "planned"
            vehicle.plannedPath = path
            vehicle.desiredPaths = None
            vehicle.status = "lanechange"
            diagnostic_trace.record_negotiation(vehicle, path, "top5_clear",
                details={"sender_rank": path.offer_rank})
            return
        if path.offer_state != "selected":
            path.negotiationID = sorted({c["collideID"] for c in collisions})


def receiver_vote(vehicle, packet, obstacles, traci, tiv, frame_timings=None):
    """Time the response calculation once a conflicting offer reaches 'started'.

    The total includes alternative generation and scoring, and excludes the
    initial conflict check, the 'started' trace write and central aggregation.
    """
    if (vehicle.status == "lanechange" or vehicle.pos_x > 300 or vehicle.lane != 1
            or vehicle.isWaitAgree or not vehicle.plannedPath):
        return None
    if packet not in vehicle.receivedPaths:
        return None
    hits, _ = vehicle.checkPathCollision(vehicle.plannedPath, [packet], s_type="desired")
    if not hits:
        return None
    # Match judge_yield: one start per receiver and conflicting offer, before
    # evaluating alternatives, even if the attempt is rejected or deferred.
    diagnostic_trace.record_negotiation(vehicle, packet, "started", collision=hits[0])
    if frame_timings is None:
        return evaluate_conflicting_offer(vehicle, packet, hits[0], obstacles, traci, tiv)

    start_ns = perf_counter_ns()
    vote = evaluate_conflicting_offer(vehicle, packet, hits[0], obstacles, traci, tiv)
    elapsed_ns = perf_counter_ns() - start_ns
    count, total_ns = frame_timings.get(vehicle.id, (0, 0))
    frame_timings[vehicle.id] = count + 1, total_ns + elapsed_ns
    return vote


def evaluate_conflicting_offer(vehicle, packet, collision, obstacles, traci, tiv):
    sent = packet.tiv_by_receiver.get(vehicle.id)
    if not sent or not sent.get("region"):
        return None
    alternatives = vehicle.generateAlterPath(collision, obstacles)
    eligible = ranked([p for p in alternatives if not p.isLaneChange])
    for rank, path in enumerate(eligible, 1):
        try:
            result = prediction.evaluate(vehicle, packet, path, vehicle.simTime, sent["region"])
            accept = result["decision"] == "accept"
        except (AttributeError, IndexError, TypeError, ValueError, ZeroDivisionError):
            # Same fallback as judge_yield when the simple predictor cannot score.
            try:
                score = tiv.score(vehicle, vehicle.plannedPath, sent["region"],
                                  traci.vehicle.getAllowedSpeed(vehicle.id),
                                  traci.vehicletype.getAccel(vehicle.typeID))
            except ValueError:
                return None
            accept = score["value"] >= sent["value"]
        if accept:
            return rank, path
    return None


def resolve_frame(vehicles, running, packets, obstacles, traci, tiv):
    """Choose one offer per sender before live controllers consume this frame."""
    offers = {}
    for p in packets:
        if p.type == "desired" and getattr(p, "offer_state", None) == "open":
            offers.setdefault(p.vehID, []).append(p)
    if not offers:
        return packets
    live = {v.id: v for v in vehicles if v.id in running}
    snapshots = {}
    claimed = set()
    winners = set()
    frame_timings = {} if diagnostic_trace.RECEIVER_TIMING_AUDIT else None
    frame_time = traci.simulation.getTime()
    for sender, options in offers.items():
        origin = live[sender]
        originals = {p.pathID: p for p in origin.desiredPaths or []}
        event_actor = copy.copy(origin)
        event_actor.simTime = frame_time
        for p in options:
            if p.pathID not in originals:
                continue
            votes = {}
            for rid in p.negotiationID:
                if rid not in live or rid in claimed:
                    break
                if rid not in snapshots:
                    v = copy.copy(live[rid])
                    v.receiveAgreeID = list(v.receiveAgreeID)
                    v.receiveMCM(packets)
                    v.updateStatus(running)
                    snapshots[rid] = v
                vote = receiver_vote(snapshots[rid], p, obstacles, traci, tiv, frame_timings)
                if vote is None:
                    break
                votes[rid] = vote
            unanimous = bool(votes) and len(votes) == len(p.negotiationID)
            diagnostic_trace.record_negotiation(event_actor, p, "top5_vote",
                details={"frame_time": frame_time, "sender_rank": p.offer_rank,
                         "unanimous": unanimous, "yield_ranks": {k: v[0] for k, v in votes.items()}})
            if unanimous:
                claimed.update(votes)
                winners.add(p.pathID)
                originals[p.pathID].offer_state = "selected"
                origin.desiredPaths = [originals[p.pathID]]
                # These paths are consumed only by the committed receiver in this frame.
                p.receiver_choices = {rid: v[1] for rid, v in votes.items()}
                break
        else:
            # Keep checking these geometries for a clear merge until their normal
            # expiry, but do not vote twice on the same rejected options.
            for p in originals.values():
                p.offer_state = "rejected"
    if frame_timings:
        diagnostic_trace.record_receiver_timings(frame_time, frame_timings)
    return [p for p in packets if getattr(p, "offer_state", None) != "open"
            or p.type != "desired" or p.pathID in winners]
