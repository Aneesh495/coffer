"""
Unit test suite for bank network simulation and liquidity stress algorithms.
"""

from pathlib import Path
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import Mock, patch
from simulator.bank_network_sim import BankNetworkSimulator, LocalMockEngine
from simulator.liquidity_stress_sim import LiquidityStressSimulator
from coffer_sdk.client import CofferClient
from coffer_sdk.models import NettingObligation, TransferResponse


class TestSimulatorEngines(unittest.TestCase):

    def test_local_mock_engine_transfer(self):
        engine = LocalMockEngine()
        sim = BankNetworkSimulator(use_mock=True)
        req = sim.generate_random_transfer()
        res = engine.transfer(req)

        self.assertEqual(res["state"], "SETTLED")
        self.assertIn("PMT-", res["payment_id"])
        self.assertGreater(engine.cleared_count, 0)
        self.assertGreater(engine.total_volume, 0.0)

    def test_bank_network_simulation_batch(self):
        sim = BankNetworkSimulator(use_mock=True)
        res = sim.run_simulation(total_transfers=50)

        self.assertEqual(res["total"], 50)
        self.assertEqual(res["success"], 50)
        self.assertEqual(res["failed"], 0)
        self.assertGreater(res["gross_volume"], 0.0)
        self.assertGreater(res["rate_tps"], 0.0)

    def test_remote_simulation_does_not_count_unsettled_responses_as_cleared(self):
        client = Mock(spec=CofferClient)
        client.execute_transfer.side_effect = [
            TransferResponse("payment-1", "id-1", "QUARANTINED", "FEDNOW", 0, "", ""),
            TransferResponse("payment-2", "id-2", "SETTLED", "RTP", 1, "ref-2", ""),
        ]
        sim = BankNetworkSimulator(client=client)
        request = sim.generate_random_transfer()
        request.amount = "25.00"
        with patch.object(sim, "generate_random_transfer", return_value=request), \
             redirect_stdout(StringIO()) as output:
            result = sim.run_simulation(total_transfers=2)

        self.assertEqual(result["success"], 1)
        self.assertEqual(result["failed"], 1)
        self.assertEqual(result["gross_volume"], 25.00)
        self.assertEqual(result["rail_breakdown"], {"RTP": 1})
        self.assertIn("1 (50.0%)", output.getvalue())

    def test_bank_network_cli_rejects_nonpositive_transfer_counts(self):
        python_dir = Path(__file__).resolve().parents[1]
        for value in ("0", "-2"):
            with self.subTest(value=value):
                result = subprocess.run(
                    [sys.executable, "-m", "simulator.bank_network_sim", "--mock", "-n", value],
                    cwd=python_dir, capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("must be a positive transfer count", result.stderr)
                self.assertNotIn("Starting Bank Network Simulation", result.stdout)
                self.assertNotIn("Traceback", result.stderr)

    def test_liquidity_stress_netting_zero_sum(self):
        sim = LiquidityStressSimulator()
        obligations = [
            NettingObligation(obligation_id="O1", debtor_bic="CHASUS33XXX", creditor_bic="BOFAUS3NXXX", currency="USD", amount="500000.00"),
            NettingObligation(obligation_id="O2", debtor_bic="BOFAUS3NXXX", creditor_bic="CITIUS33XXX", currency="USD", amount="400000.00"),
            NettingObligation(obligation_id="O3", debtor_bic="CITIUS33XXX", creditor_bic="CHASUS33XXX", currency="USD", amount="450000.00"),
        ]
        result = sim.run_netting_cycle(obligations)

        self.assertEqual(result["total_obligations"], 3)
        self.assertEqual(result["gross_volume"], 1350000.00)
        self.assertTrue(result["is_balanced"])
        # Chase owes 500k, receives 450k -> net -50k
        # BofA owes 400k, receives 500k -> net +100k
        # Citi owes 450k, receives 400k -> net -50k
        positions = result["net_positions"]
        self.assertAlmostEqual(positions["CHASUS33XXX"], -50000.00, places=2)
        self.assertAlmostEqual(positions["BOFAUS3NXXX"], 100000.00, places=2)
        self.assertAlmostEqual(positions["CITIUS33XXX"], -50000.00, places=2)
        self.assertAlmostEqual(sum(positions.values()), 0.00, places=2)


    def test_cascade_summary_reports_actual_unwind_result(self):
        obligation = NettingObligation(
            obligation_id="O1", debtor_bic="CHASUS33XXX",
            creditor_bic="BOFAUS3NXXX", currency="USD", amount="5000000.00",
        )
        for random_value, expected, solvency in [
            (0.99, "FAILED", "False (in 10 iterations)"),
            (0.00, "SUCCESS", "True (in 1 iterations)"),
        ]:
            with self.subTest(result=expected):
                sim = LiquidityStressSimulator()
                output = StringIO()
                with patch.object(sim, "generate_random_obligations", return_value=[obligation]), \
                     patch("simulator.liquidity_stress_sim.random.random", return_value=random_value), \
                     redirect_stdout(output):
                    sim.run_stress_experiment(obligation_count=1)
                self.assertIn(f"Post-Unwind Solvency Achieved : {solvency}", output.getvalue())
                self.assertIn(f"Systemic Cascade Contained    : {expected}\n", output.getvalue())


if __name__ == "__main__":
    unittest.main()
