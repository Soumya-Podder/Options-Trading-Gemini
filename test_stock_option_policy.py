"""Offline tests for premium limits, cost-aware ranking and durable entry caps."""

import multiprocessing
import tempfile
import unittest
import time
from pathlib import Path

from stock_option_policy import DailyTradeGate, premium_plan, rank_candidates, signal_quality
from stock_option_policy import option_chain_request_slot


def _chain_slot_worker(path,start,results):
    start.wait(10)
    with option_chain_request_slot(0.12,path):
        results.put(time.time())


class SharedChainPacingTests(unittest.TestCase):
    def test_processes_share_request_spacing(self):
        with tempfile.TemporaryDirectory() as folder:
            path=str(Path(folder)/'slot.txt');start=multiprocessing.Event();results=multiprocessing.Queue()
            workers=[multiprocessing.Process(target=_chain_slot_worker,args=(path,start,results)) for _ in range(3)]
            try:
                for process in workers:process.start()
                start.set()
                stamps=sorted(results.get(timeout=15) for _ in workers)
                for process in workers:
                    process.join(10);self.assertEqual(process.exitcode,0)
                self.assertTrue(all(b-a>=0.11 for a,b in zip(stamps,stamps[1:])),stamps)
            finally:
                for process in workers:
                    if process.is_alive():process.terminate();process.join(5)
                results.close();results.join_thread()

    def test_http_failure_releases_the_shared_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            path=str(Path(folder)/'slot.txt')
            with self.assertRaises(RuntimeError):
                with option_chain_request_slot(0,path):raise RuntimeError('request failed')
            with option_chain_request_slot(0,path):
                pass
            self.assertGreater(float(Path(path).read_text().strip()),0)


def _reserve_worker(directory, start, results):
    start.wait(10)
    results.put(DailyTradeGate(directory).reserve("2026-10-22", {"symbol": "TEST"}))


class PremiumPlanTests(unittest.TestCase):
    def test_target_and_stop_respect_requested_percentages_after_rounding(self):
        plan = premium_plan(101.03, 1000, lambda *_: 40.0)
        self.assertIsNotNone(plan)
        self.assertAlmostEqual(plan["hard_target_price"], 104.05)
        self.assertAlmostEqual(plan["initial_sl"], 100.55)
        self.assertLessEqual((plan["hard_target_price"] / 101.03 - 1) * 100, 3.0)
        self.assertLessEqual((1 - plan["initial_sl"] / 101.03) * 100, 0.5)
        self.assertEqual(plan["hard_target_price"], plan["min_rr_target_price"])
        self.assertEqual(plan["trail_jump"], 0)

    def test_charges_and_exit_slippage_are_included_in_net_ratio(self):
        calls = []

        def charges(buy, sell, qty):
            calls.append((buy, sell, qty))
            return 60.0

        plan = premium_plan(100, 1000, charges)
        self.assertIsNotNone(plan)
        self.assertEqual(calls, [(100.0, 103.0, 1000), (100.0, 99.5, 1000)])
        self.assertAlmostEqual(plan["expected_net_reward"], 2837.0)
        self.assertAlmostEqual(plan["expected_net_risk"], 659.5)
        self.assertAlmostEqual(plan["expected_net_rr"], 2837.0 / 659.5)
        self.assertAlmostEqual(plan["estimated_costs"], 163.0)
        self.assertGreaterEqual(plan["expected_net_rr"], 3.0)

    def test_costs_can_reject_a_gross_six_to_one_trade(self):
        self.assertIsNotNone(premium_plan(100, 50, lambda *_: 0, slippage_pct=0))
        self.assertIsNone(premium_plan(100, 50, lambda *_: 40, slippage_pct=0))

    def test_boundary_ratio_and_one_tick_risk(self):
        plan = premium_plan(10, 1000, lambda *_: 0, min_net_rr=6, slippage_pct=0)
        self.assertIsNotNone(plan)
        self.assertAlmostEqual(plan["opt_1r"], 0.05)
        self.assertAlmostEqual(plan["expected_net_rr"], 6.0)
        self.assertIsNone(premium_plan(9.99, 1000, lambda *_: 0, slippage_pct=0))
        self.assertIsNone(premium_plan(10, 1000, lambda *_: 0, min_net_rr=6.01, slippage_pct=0))

    def test_rejects_invalid_nonfinite_or_nonpositive_inputs(self):
        for value in (0, -1, float("nan"), float("inf"), "bad"):
            with self.subTest(entry=value):
                self.assertIsNone(premium_plan(value, 1000, lambda *_: 0))
        for qty in (0, -1, 1.5, True, float("inf")):
            with self.subTest(qty=qty):
                self.assertIsNone(premium_plan(100, qty, lambda *_: 0))
        for options in ({"stop_pct": 0}, {"stop_pct": 100}, {"target_pct": -1},
                        {"min_net_rr": 0}, {"slippage_pct": -0.1}):
            with self.subTest(options=options):
                self.assertIsNone(premium_plan(100, 1000, lambda *_: 0, **options))
        for invalid_fee in (-1, float("nan"), float("inf")):
            with self.subTest(invalid_fee=invalid_fee):
                self.assertIsNone(premium_plan(100, 1000, lambda *_: invalid_fee))

    def test_rupee_target_sizes_smallest_lot_count_and_caps_risk(self):
        plan = premium_plan(100, 100, lambda *_:40, target_pct=10, stop_pct=1,
                            min_net_rr=1.2, rupee_target=2000, max_lots=3, rupee_max_risk=1000)
        self.assertEqual(plan["lots"], 3)
        self.assertEqual(plan["qty"], 300)
        self.assertGreaterEqual(plan["expected_net_reward"], 2000)
        self.assertLessEqual(plan["rupee_target_price"], plan["hard_target_price"])
        self.assertGreater(plan["trail_jump"], 0)
        for limits in ({"max_lots":2,"rupee_max_risk":1000}, {"max_lots":3,"rupee_max_risk":100}):
            self.assertIsNone(premium_plan(100,100,lambda *_:40,target_pct=10,stop_pct=1,
                min_net_rr=1.2,rupee_target=2000,**limits))



class RupeeTargetRatioTests(unittest.TestCase):
    def test_target_can_rise_above_minimum_to_preserve_ratio(self):
        plan = premium_plan(50,430,lambda *_:100,target_pct=12,stop_pct=5,
                            min_net_rr=1.5,rupee_target=1200,max_lots=2,rupee_max_risk=1800)
        self.assertIsNotNone(plan)
        self.assertGreater(plan["net_profit_target"],1200)
        self.assertGreaterEqual(plan["expected_net_rr"],1.5)
        self.assertLessEqual(plan["rupee_target_price"],plan["hard_target_price"])
        self.assertLessEqual(plan["expected_net_risk"],1800)


class RankingTests(unittest.TestCase):
    def test_execution_quality_can_choose_cleaner_entry_without_favouring_day_gain(self):
        base={'signal_quality':80,'expected_net_rr':2,'confirmation_age_seconds':30}
        stretched={**base,'symbol':'BIG_GAIN','day_change_pct':10,'spread_fraction_of_initial_risk':.39}
        clean={**base,'symbol':'CLEAN','day_change_pct':3,'spread_fraction_of_initial_risk':.10}
        ranked=rank_candidates([stretched,clean],[],1000)
        self.assertEqual(ranked[0]['symbol'],'CLEAN')
        self.assertGreater(ranked[0]['selection_analysis']['execution_bonus'],ranked[1]['selection_analysis']['execution_bonus'])
        self.assertLessEqual(ranked[0]['selection_analysis']['execution_bonus'],8)

    def test_quality_precedes_net_ratio_after_qualification(self):
        low = {"symbol": "FAST", "day_change_pct": 10, "signal_quality": 99, "expected_net_rr": 3}
        high = {"symbol": "CALM", "day_change_pct": 2.2, "signal_quality": 1, "expected_net_rr": 4}
        self.assertEqual(rank_candidates([low, high]), [low, high])

    def test_quality_then_symbol_then_original_order_break_ties(self):
        candidates = [
            {"symbol": "B", "expected_net_rr": 4, "signal_quality": 2},
            {"symbol": "A", "expected_net_rr": 4, "signal_quality": 2, "id": 1},
            {"symbol": "A", "expected_net_rr": 4, "signal_quality": 2, "id": 2},
            {"symbol": "Z", "expected_net_rr": 4, "signal_quality": 3},
            {"symbol": "EMPTY", "expected_net_rr": 4},
        ]
        self.assertEqual(rank_candidates(candidates), [candidates[i] for i in (3, 1, 2, 0, 4)])
        self.assertEqual(signal_quality({}), 0)
        self.assertEqual(signal_quality({"signal_quality": float("nan")}), 0)


class DailyTradeGateTests(unittest.TestCase):
    def test_four_entry_limit_preserves_consumed_slots_across_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            gate=DailyTradeGate(directory,4)
            for slot in range(1,5):
                self.assertTrue(gate.reserve('2026-10-26',{'symbol':'TEST'},slot))
                gate.mark_closed('2026-10-26',{},slot)
            restarted=DailyTradeGate(directory,4)
            self.assertEqual(restarted.count_entries('2026-10-26'),4)
            self.assertTrue(restarted.has_entry('2026-10-26'))
            self.assertFalse(restarted.reserve('2026-10-26',{},1))
            with self.assertRaises(ValueError):restarted.reserve('2026-10-26',{},5)

    def test_reservation_survives_restart_and_close(self):
        with tempfile.TemporaryDirectory() as directory:
            gate = DailyTradeGate(directory)
            self.assertIsNone(gate.read("2026-10-22"))
            self.assertTrue(gate.reserve("2026-10-22", {"symbol": "TEST"}))
            restarted = DailyTradeGate(directory)
            self.assertTrue(restarted.has_entry("2026-10-22"))
            self.assertFalse(restarted.reserve("2026-10-22", {"symbol": "SECOND"}))
            self.assertEqual(restarted.read("2026-10-22")["details"]["symbol"], "TEST")
            restarted.mark_closed("2026-10-22", {"net_pnl": -50})
            self.assertEqual(restarted.read("2026-10-22")["state"], "closed")
            self.assertFalse(restarted.reserve("2026-10-22", {}))
            self.assertTrue(restarted.reserve("2026-10-23", {}))

    def test_two_slots_survive_restart_and_trail_update(self):
        with tempfile.TemporaryDirectory() as directory:
            gate = DailyTradeGate(directory, 2)
            day = "2026-10-22"
            for slot in (1,2):
                self.assertTrue(gate.reserve(day, {"position":{"current_sl":99}}, slot))
            self.assertEqual(gate.count_entries(day),2)
            self.assertTrue(gate.has_entry(day))
            self.assertFalse(gate.reserve(day,{},2))
            gate.update_position(day,2,{"current_sl":101})
            restarted = DailyTradeGate(directory,2)
            self.assertEqual(restarted.read(day,2)["details"]["position"]["current_sl"],101)
            gate.mark_closed(day,{},1)
            self.assertEqual(gate.count_entries(day),2)
            self.assertEqual(restarted.read(day,2)["state"],"reserved")

    def test_legacy_reservation_consumes_first_slot(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory,"2026-10-22.json").write_text("{")
            gate = DailyTradeGate(directory,2)
            self.assertEqual(gate.count_entries("2026-10-22"),1)
            self.assertFalse(gate.reserve("2026-10-22",{},1))
            self.assertTrue(gate.reserve("2026-10-22",{},2))

    def test_multiple_processes_can_reserve_exactly_once(self):
        context = multiprocessing.get_context("spawn")
        with tempfile.TemporaryDirectory() as directory:
            start, results = context.Event(), context.Queue()
            workers = [context.Process(target=_reserve_worker, args=(directory, start, results)) for _ in range(4)]
            try:
                for worker in workers:
                    worker.start()
                start.set()
                outcomes = [results.get(timeout=15) for _ in workers]
                for worker in workers:
                    worker.join(timeout=10)
                    self.assertEqual(worker.exitcode, 0)
                self.assertEqual(outcomes.count(True), 1)
                self.assertEqual(outcomes.count(False), 3)
            finally:
                for worker in workers:
                    if worker.is_alive():
                        worker.terminate()
                        worker.join(timeout=5)
                results.close()

    def test_partial_or_corrupt_reservation_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "2026-10-22.json").write_text("{", encoding="utf-8")
            gate = DailyTradeGate(directory)
            self.assertTrue(gate.has_entry("2026-10-22"))
            self.assertFalse(gate.reserve("2026-10-22", {}))
            self.assertEqual(gate.read("2026-10-22")["state"], "unreadable")

    def test_invalid_dates_and_invalid_details_do_not_consume_day(self):
        with tempfile.TemporaryDirectory() as directory:
            gate = DailyTradeGate(directory)
            for day in ("../2026-10-22", "20261022", "2026-02-30"):
                with self.subTest(day=day), self.assertRaises(ValueError):
                    gate.reserve(day, {})
            with self.assertRaises(ValueError):
                gate.reserve("2026-10-22", {"invalid": float("nan")})
            self.assertFalse(gate.has_entry("2026-10-22"))
            with self.assertRaises(FileNotFoundError):
                gate.mark_closed("2026-10-22", {})

    def test_equity_ema9_runner_holds_r1_and_exits_on_ema9_breach(self):
        from datetime import datetime, timedelta, timezone
        from types import SimpleNamespace
        from dhan_dynamic_fno_stock_bot import paper_exit

        IST = timezone(timedelta(hours=5, minutes=30))
        now = datetime(2026, 11, 25, 11, 15, tzinfo=IST)
        cfg = SimpleNamespace(
            slippage_pct=0.0, rupee_target=1500.0, runner_target=10000.0,
            rupee_max_risk=1500.0, staged_profit=False, max_hold_bars_5m=12,
            runner_max_hold_minutes=90, no_progress_bars=3, max_spread_pct=3.5,
        )
        quote = {
            "received_epoch": now.timestamp(),
            "depth": {"buy": [{"price": 20.5, "quantity": 5000}], "sell": [{"price": 20.6, "quantity": 5000}]},
        }
        base_pos = {
            "symbol": "DABUR", "opt_type": "CE", "qty": 1250, "lots": 1, "lot_size": 1250,
            "entry_price": 13.20, "initial_sl": 12.00, "current_sl": 12.00,
            "entry_epoch": (now - timedelta(minutes=30)).timestamp(),
            "peak_bid": 20.5, "peak_net_pnl": 9000.0, "trail_jump": 0.5,
            "opt_1r": 1.20, "rupee_target_price": 14.50, "net_profit_target": 1500.0,
            "chosen_rr_target": 2.0, "conf_close": 412.0, "current_spot_ltp": 423.0,
            "order_block_structure": {"small_profit_target": 415.0},
            "equity_ema9": 421.0, "equity_ema_epoch": now.timestamp() - 30, "equity_ema_breached": False,
        }
        # While equity holds above EMA9, runner must NOT exit at R1 / RUPEE_TARGET
        self.assertIsNone(paper_exit(dict(base_pos), quote, now, cfg))

        # Once equity closes below EMA9 with >= 1.5R peak, exits via EQUITY_EMA9_TRAIL_EXIT
        breached_pos = {**base_pos, "equity_ema_breached": True}
        res = paper_exit(breached_pos, quote, now, cfg)
        self.assertIsNotNone(res)
        self.assertEqual(res[1], "EQUITY_EMA9_TRAIL_EXIT")

        # Holding above EMA9 (or supportive OI) extends past 60m up to 150m even near flat net
        flat_quote = {
            "received_epoch": now.timestamp(),
            "depth": {"buy": [{"price": 13.10, "quantity": 5000}], "sell": [{"price": 13.20, "quantity": 5000}]},
        }
        held_86m = {
            **base_pos,
            "entry_epoch": (now - timedelta(minutes=86)).timestamp(),
            "peak_bid": 14.8, "peak_net_pnl": 1000.0,
            "equity_ema_breached": False, "oi_supportive": True,
        }
        self.assertIsNone(paper_exit(held_86m, flat_quote, now, cfg))

        # Opposing OI shift in profit exits cleanly via OI_SHIFT_PROFIT_EXIT
        opp_oi_pos = {
            **base_pos,
            "oi_opposing_shift": True,
            "oi_assessed_epoch": now.timestamp() - 10,
        }
        res_oi = paper_exit(opp_oi_pos, quote, now, cfg)
        self.assertIsNotNone(res_oi)
        self.assertEqual(res_oi[1], "OI_SHIFT_PROFIT_EXIT")


if __name__ == "__main__":
    unittest.main()
