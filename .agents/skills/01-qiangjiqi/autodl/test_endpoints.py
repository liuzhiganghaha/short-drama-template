"""离线验证新实例链接，禁止访问真实账户或调用创建命令。"""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

import retry_until_available as app


def machine(uid, status="running", n=1):
    return dict(uuid=uid, status=status, name=f"短剧制作-终端{n}")


class EndpointTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for key, value in dict(ROOT=root, ENDPOINTS=root/"端点.json", STATE=root/"状态.json",
                               TOKEN_NAME="测试").items():
            self.enterContext(patch.object(app, key, value))
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.object(app, "show_balance", return_value=1))
        self.enterContext(patch.object(app.time, "sleep"))
        self.enterContext(patch.object(app, "read_token", side_effect=AssertionError("禁止联网")))
        self.create = self.enterContext(patch.object(app.subprocess, "run"))
        self.create.side_effect = lambda args, **kw: app.subprocess.CompletedProcess(
            args, 0, f"实例创建成功，实例 ID：pro-new{args[-1][-1]}\n请求 ID：test", "")
        self.ls = self.enterContext(patch.object(app, "list_instances"))
        self.url = self.enterContext(patch.object(app, "get_6008_url", side_effect=lambda uid: "https://" + uid))
        app.save_endpoints([app.endpoint_entry("pro-old", "https://pro-old")])

    def result(self):
        return json.loads(app.STATE.read_text())["抢到的机器"]

    def test_reused_name_and_delayed_start(self):
        old = machine("pro-old", "shutdown")
        self.ls.side_effect = [[old], [old], [old, machine("pro-new1","starting")],
                               [old, machine("pro-new1")], [machine("pro-new1"), old]]
        app.grab_many(1, {})
        self.assertEqual(self.result()[0]["6008端口访问链接"], "https://pro-new1")
        self.assertNotIn("https://pro-old", self.output.getvalue())
        self.assertEqual(self.create.call_count, 1)
        self.assertEqual([a.args[0] for a in self.url.call_args_list], ["pro-new1"]*2)

    def test_parallel_order_and_existing(self):
        old = machine("pro-old", n=3)
        self.ls.side_effect = [[old]] + [[old, machine("pro-new2", n=2), machine("pro-new1")]]*3
        app.grab_many(2, {}, parallel=True)
        self.assertEqual([m["6008端口访问链接"] for m in self.result()], ["https://pro-new1","https://pro-new2"])
        self.assertNotIn("https://pro-old", self.output.getvalue())
        self.assertEqual(len(app.load_endpoints()["测试"]), 3)

    def test_shutdown_before_summary(self):
        self.ls.side_effect = [[], [machine("pro-new1")], [machine("pro-new1","shutdown")]]
        app.grab_many(1, {})
        self.assertFalse(self.result()[0]["6008端口访问链接"])
        self.assertNotIn("https://", self.output.getvalue())
        self.assertNotIn("测试", app.load_endpoints())

    def test_snapshot_mismatch(self):
        for item in [dict(uuid="pro-old"), dict(instance_uuid="pro-old"), dict(status="shutdown")]:
            with self.assertRaises(RuntimeError):
                app.check_instance(item, "pro-new1")
        with self.assertRaises(RuntimeError):
            app.running_url(dict(machine("pro-new1"), service_6008_domain="pro-old"))

    def test_old_domain_under_new_id(self):
        old = dict(machine("pro-old", "shutdown"), service_6008_domain="pro-old")
        self.ls.return_value = [old, machine("pro-new1")]
        self.url.side_effect = lambda uid: "https://pro-old/"
        app.show_instances()
        self.assertNotIn("https://pro-old", self.output.getvalue())
        self.assertFalse(app.load_endpoints()["测试"][0]["6008端口访问链接"])

    def test_summary_failure_never_uses_cache(self):
        self.ls.side_effect = [[], [machine("pro-new1")], TimeoutError()]
        app.grab_many(1, {})
        self.assertFalse(self.result()[0]["6008端口访问链接"])
        self.assertNotIn("https://", self.output.getvalue())
        self.assertEqual(self.create.call_count, 1)

    def test_timeout_does_not_recreate(self):
        self.ls.return_value = [machine("pro-old","shutdown")]
        with patch.object(app.time, "monotonic", side_effect=[0,301]):
            app.grab_many(1, {})
        self.assertFalse(self.result()[0]["6008端口访问链接"])
        self.assertEqual(self.create.call_count, 1)
        self.url.assert_not_called()

    def test_single_and_list(self):
        self.ls.return_value = [machine("pro-old","shutdown"),machine("pro-new1")]
        app.report_existing(self.ls.return_value[:1])
        app.record_success(1, "实例创建成功，实例 ID：pro-new1", baseline={"pro-old"})
        self.assertIn("https://pro-new1", self.output.getvalue())
        app.show_instances()
        self.assertNotIn("https://pro-old", self.output.getvalue())


if __name__ == "__main__":
    unittest.main()
