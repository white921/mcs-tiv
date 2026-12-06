import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "func"))
import merge_top_five as top


class RankedOffersTest(unittest.TestCase):
    def test_sender_checks_only_the_five_cheapest_after_generation(self):
        car = NS(id="a", pathID=0, receivedPaths=[])
        paths = [NS(cf=i, isLaneChange=True) for i in range(6)]
        top.start_offers(car, paths)
        car.checkPathCollision = lambda p, *a, **k: ([{"collideID":"b"}] if p.cf < 4 else [], [])
        top.prepare_sender(car)
        self.assertIs(car.plannedPath, paths[4])
        self.assertEqual(car.plannedPath.offer_rank, 5)
        self.assertIsNone(car.desiredPaths)

    def test_receiver_counts_a_conflicting_offer_once_before_its_decision(self):
        packet = NS(tiv_by_receiver={"b": {"region": {"id": 1}}})
        collision = {"path": packet}
        alternatives = [NS(cf=i, isLaneChange=False) for i in range(3)]
        receiver = NS(id="b", status="free", pos_x=230, lane=1, isWaitAgree=False,
                      plannedPath=object(), receivedPaths=[packet], simTime=1.0,
                      checkPathCollision=Mock(return_value=([collision], [])),
                      generateAlterPath=Mock(return_value=alternatives))
        for decisions in (["reject"] * 3, ["reject", "accept"]):
            with self.subTest(decisions=decisions), patch.object(
                    top.diagnostic_trace, "record_negotiation") as trace, patch.object(
                    top.prediction, "evaluate", side_effect=[{"decision": d} for d in decisions]):
                result = top.receiver_vote(receiver, packet, [], None, None)
                self.assertEqual(result is not None, "accept" in decisions)
                trace.assert_called_once_with(receiver, packet, "started", collision=collision)
        packet.tiv_by_receiver.clear()
        with patch.object(top.diagnostic_trace, "record_negotiation") as trace:
            self.assertIsNone(top.receiver_vote(receiver, packet, [], None, None))
            trace.assert_called_once_with(receiver, packet, "started", collision=collision)
        receiver.checkPathCollision.return_value = ([], [])
        with patch.object(top.diagnostic_trace, "record_negotiation") as trace:
            self.assertIsNone(top.receiver_vote(receiver, packet, [], None, None))
            trace.assert_not_called()

    def test_no_partial_agreement_and_no_double_assignment(self):
        def sender(name, count):
            s = NS(id=name, pathID=0, simTime=1)
            top.start_offers(s, [NS(cf=i, isLaneChange=True) for i in range(count)])
            return s
        a, b = sender("a", 2), sender("b", 1)
        p, q = a.desiredPaths
        r = b.desiredPaths[0]
        p.negotiationID = ["x","y"]
        q.negotiationID = r.negotiationID = ["x"]
        vehicles = [a,b] + [NS(id=k, receiveAgreeID=[], receiveMCM=Mock(), updateStatus=Mock()) for k in ("x","y")]
        packets = [copy.copy(i) for i in (p,q,r)]
        def vote(v, packet, *args):
            return (2, "yield") if v.id=="x" else None
        with patch.object(top,"receiver_vote",side_effect=vote):
            sent = top.resolve_frame(vehicles, [v.id for v in vehicles], packets, [], NS(simulation=NS(getTime=lambda:1.1)), None)
        self.assertEqual([u.pathID for u in sent], [q.pathID])
        self.assertEqual(sent[0].receiver_choices, {"x":"yield"})
        self.assertEqual(a.desiredPaths, [q])
        self.assertEqual(r.offer_state, "rejected")


if __name__ == "__main__":
    unittest.main()
