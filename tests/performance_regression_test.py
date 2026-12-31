"""Deterministic fallback cadence and parity tests, no real desktop or IO."""
from collections import namedtuple
import sys
from pathlib import Path
import threading
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"companion"))
import legacy_metrics as lm
from boer_pc import Service, Media


class Clock:
    def __init__(self):
        self.now = 100.
        self.waits = []
    def monotonic(self):
        return self.now
    def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds + 1e-9


Win = namedtuple("Win","user system idle interrupt dpc")
Linux = namedtuple("Linux","user nice system idle iowait irq softirq steal guest guest_nice")


class PerformanceRegression(unittest.TestCase):
    def test_cpu_delta_matches_platform_semantics(self):
        self.assertEqual(lm.cpu_usage(Win(0,0,0,0,0),Win(10,5,80,3,2)),20.0)
        # guest/guest_nice already included; iowait is idle, not busy
        self.assertEqual(lm.cpu_usage(Linux(*([0]*10)),Linux(20,0,10,50,20,0,0,0,5,0)),30.0)
        self.assertIsNone(lm.cpu_usage(Win(0,0,0,0,0),Win(0,0,0,0,0)))
        self.assertEqual(lm.cpu_usage(Win(10,0,0,0,0),Win(9,5,5,0,0)),50.0)

    def test_first_interval_only_and_bounded_cache(self):
        clock=Clock()
        cpu=Mock(side_effect=[Win(0,0,0,0,0),Win(10,0,90,0,0),Win(15,0,95,0,0),
                              Win(20,0,100,0,0)])
        mem=Mock(return_value=SimpleNamespace(percent=41.2))
        disk=Mock(return_value=SimpleNamespace(percent=34.7))
        with patch.object(lm,"time",clock), patch.object(lm.psutil,"cpu_times",cpu), \
                patch.object(lm.psutil,"virtual_memory",mem), patch.object(lm.psutil,"disk_usage",disk):
            metrics=lm.LegacyMetrics()
            names={"cpu","memory","disk"}
            self.assertEqual(metrics.sample(names),{"cpu":10,"memory":41,"disk":35})
            self.assertEqual(len(clock.waits),1)
            # All request threads share a real interval, not thread-local zeros.
            barrier=threading.Barrier(8)
            output=[]
            def run():
                barrier.wait()
                output.append(metrics.sample(names))
            threads=[threading.Thread(target=run) for _ in range(8)]
            for t in threads:t.start()
            for t in threads:t.join()
            self.assertEqual(output,[{"cpu":10,"memory":41,"disk":35}]*8)
            self.assertEqual(cpu.call_count,2)
            self.assertEqual(mem.call_count,1)
            self.assertEqual(disk.call_count,1)
            self.assertEqual(len(clock.waits),1)
            clock.now+=.21
            self.assertEqual(metrics.sample(names)["cpu"],50)
            self.assertEqual(mem.call_count,2)
            self.assertEqual(disk.call_count,1)
            clock.now+=3.01
            metrics.sample(names)
            self.assertEqual(disk.call_count,2)
            self.assertEqual(len(clock.waits),1)

    def test_long_idle_gap_rewarms_fresh_cpu_delta(self):
        clock=Clock()
        cpu=Mock(side_effect=[Win(0,0,0,0,0),Win(10,0,90,0,0),
                              Win(110,0,990,0,0),Win(190,0,1010,0,0)])
        with patch.object(lm,"time",clock), patch.object(lm.psutil,"cpu_times",cpu):
            metrics=lm.LegacyMetrics()
            self.assertEqual(metrics.sample({"cpu"}),{"cpu":10})
            clock.now += 60
            self.assertEqual(metrics.sample({"cpu"}),{"cpu":80})
            self.assertEqual(cpu.call_count,4)
            self.assertEqual(len(clock.waits),2)

    def test_native_partial_only_samples_missing(self):
        service=Service(Media())
        service.native_metrics=SimpleNamespace(sample=lambda:{"cpu":19,"memory":39,"pc_activity":"active"})
        service.legacy_metrics=Mock()
        service.legacy_metrics.sample.return_value={"disk":60}
        self.assertEqual(service.metrics(include_activity=True),
                         {"cpu":19,"memory":39,"disk":60,"pc_activity":"active"})
        service.legacy_metrics.sample.assert_called_once_with({"disk"})

    def test_complete_native_never_samples_fallback(self):
        service=Service(Media())
        service.native_metrics=SimpleNamespace(sample=lambda:{"cpu":18,"memory":37,"disk":25})
        service.legacy_metrics=Mock()
        self.assertEqual(service.metrics(),{"cpu":18,"memory":37,"disk":25})
        service.legacy_metrics.sample.assert_not_called()


if __name__=="__main__":
    unittest.main(verbosity=2)
