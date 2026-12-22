"""Real loopback regression tests for the TCP scale executable."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("g++"), "Linux and g++ required")
class TCPScaleRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.binary = Path(cls.temp.name)/"tcp_scale"
        subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Wpedantic","-pthread",
                        str(ROOT/"cpp/tcp_scale.cpp"),"-o",str(cls.binary)],check=True)

    def run_mode(self,mode):
        raw = Path(self.temp.name)/(mode+".tsv")
        result=subprocess.run([str(self.binary),"256","16",mode,"250" if mode=="backlog" else "1000",str(raw)],
                              capture_output=True,text=True,check=True,timeout=20)
        report=json.loads(result.stdout)
        self.assertEqual(report["attempts"],256)
        self.assertEqual(report["completed"],256)
        self.assertEqual(report["application_acks"]+sum(report["errors"].values()),256)
        self.assertLessEqual(report["peak_inflight"],16)
        rows=raw.read_text().splitlines()
        self.assertEqual(rows[0],"seq\tstart_ns\tend_ns\terrno\tconnected")
        self.assertTrue(all(int(r.split("\t")[2])>=int(r.split("\t")[1]) for r in rows[1:]))
        return report,rows

    def test_healthy(self):
        r,rows=self.run_mode("healthy")
        self.assertEqual((r["handshakes"],r["application_acks"],r["server_accepted"],r["server_greetings"]),(256,)*4)
        self.assertEqual(r["errors"],{})
        self.assertEqual(len(rows),2) # deterministic 1/1024 sample

    def test_refused(self):
        r,rows=self.run_mode("refused")
        self.assertEqual((r["application_acks"],r["handshakes"]), (0,0))
        self.assertEqual(r["errors"],{"111":256})
        self.assertEqual(len(rows),257)

    def test_backlog_times_out(self):
        r,rows=self.run_mode("backlog")
        self.assertEqual(r["application_acks"],0)
        self.assertEqual(r["errors"],{"110":256})
        self.assertEqual(len(rows),257)
