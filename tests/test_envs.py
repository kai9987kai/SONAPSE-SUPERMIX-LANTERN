"""Fixtures and contract checks, using diagnostics outside all release rosters."""

import unittest
from itertools import product

import evaluator
from lantern import envs
from lantern.abi import decode
from lantern.envs.base import MODES


def run(ep, choices=()):
    commands = iter(choices)
    trace = []
    while ep.frame is not None:
        action = next(commands, ep.oracle) if ep.frame[5] == 6 else 0
        trace.append((decode(ep.frame), action))
        ep.step(action)
    return trace


class EnvironmentTests(unittest.TestCase):
    def test_transport_oracle_and_reset(self):
        for module in (envs, evaluator):
            for family, mode in product(module.FAMILIES, MODES):
                ep = module.make(family, 5908307201, mode)
                start = ep.frame
                with self.assertRaises(ValueError):
                    ep.step(2)
                self.assertEqual(start, ep.frame)
                trace = run(ep)
                self.assertTrue(ep.success)
                self.assertEqual(len(trace), {"x2": 36, "x4": 72}.get(mode, 18))
                self.assertEqual(sum(t[7] for t, _ in trace), ep.total_reward)
                self.assertEqual(trace, run(ep.clone()))
                self.assertEqual(trace, run(module.make(family, 5908307201, mode)))
                prev = 0
                for obs, action in trace:
                    self.assertEqual(obs[6], prev)
                    self.assertEqual(1 << action & obs[5], 1 << action)
                    prev = action
                with self.assertRaises(RuntimeError):
                    ep.step(0)

    def test_permutation_and_reward_control_preserve_observations(self):
        for module in (envs, evaluator):
            for family in module.FAMILIES:
                x, y, z = [run(module.make(family, 5908307202, name))
                           for name in ("mixed", "permute", "random_reward")]
                for (a, i), (b, j), (c, k) in zip(x, y, z, strict=True):
                    self.assertEqual((i, i), (j, k))
                    self.assertEqual(a[:7], c[:7])
                    self.assertEqual(a[2:4] + a[1:2], b[1:4])
                    self.assertEqual((a[0], a[5:]), (b[0], b[5:]))

    def test_causal_turns(self):
        # All combinations explored for prespecified engineering fixtures.
        for module, n in ((envs, 2), (evaluator, 3)):
            for family in module.FAMILIES:
                ep = module.make(family, 5908307203, "partial")
                terminals, branches = set(), set()
                for script in product((1, 2), repeat=n):
                    copy = ep.clone()
                    trace = run(copy, script)
                    terminals.add(copy.success)
                    branches.add(tuple(t[:6] for t, _ in trace))
                    turns = [i for i, (o, _) in enumerate(trace) if o[5] == 6]
                    self.assertEqual(len(turns), n)
                    if family == "binding":
                        self.assertEqual(trace[turns[0]+1][0][7], 0)
                    if family == "async":
                        self.assertEqual(trace[turns[0]+1][0][7], 0)
                self.assertEqual(terminals, {False, True})
                if family in ("fork", "async"):
                    self.assertGreater(len(branches), 1)
                if family == "resource":
                    copy = ep.clone()
                    one = run(ep, (1, 1))
                    two = run(copy, (2, 1))
                    self.assertNotEqual(one[-2][1], two[-2][1])

    def test_ambiguity_and_identical_present(self):
        for name in ("twins", "ambiguous"):
            a, b = [envs.make("fork", 5908307204+j, name) for j in (0, 1)]
            x, y = run(a, (1,)), run(b, (1,))
            self.assertEqual(x[-2], y[-2])
            self.assertEqual(x[:-1] == y[:-1], name == "ambiguous")
            self.assertNotEqual(a.success, b.success)

    def test_history_oracle_on_resolvable_panels(self):
        for module in (envs, evaluator):
            for family, mode in product(module.FAMILIES, ("partial", "clean")):
                ep = module.make(family, 5908307206, mode)
                book = {}
                while ep.frame:
                    k, x, y, z, _, legal, _, _ = decode(ep.frame)
                    if x + y + z:
                        book[k] = 1 if x + y + z < 0 else 2
                    ep.step(book[k] if legal == 6 else 0)
                self.assertTrue(ep.success)

    def test_unknown_generative_inputs(self):
        for module in (envs, evaluator):
            with self.assertRaises(ValueError):
                module.make("unknown", 1)
            with self.assertRaises(ValueError):
                module.make(module.FAMILIES[0], 1, "unknown")


if __name__ == "__main__":
    unittest.main()
