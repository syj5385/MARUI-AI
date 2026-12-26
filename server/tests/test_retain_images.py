import unittest
from unittest.mock import patch
from ops import retain_images as retain


class Tests(unittest.TestCase):
    def test_unique_ids_and_protection(self):
        tags = {"a":["latest"],"b":["before","pre"],"c":["test"],"d":["old"]}
        times = dict(a="4",b="3",c="2",d="1")
        self.assertEqual(retain.plan(tags,times,{"d"}),(["a","b"],["c"]))
        self.assertEqual(retain.plan(tags,times,{"a"}),(["a","b"],["c","d"]))
        self.assertEqual(retain.plan({"a":["latest"]},{"a":"1"},set()),(["a"],[]))

    def test_missing_or_rolled_back_latest(self):
        with self.assertRaises(ValueError):
            retain.plan({"b":["pre"]},{"b":"3"},set())
        self.assertEqual(retain.plan({"a":["latest"],"b":["newer"],"c":["new"]},
                                     dict(a="1",b="3",c="2"),set())[1],[])

    def test_apply_limited_to_expected_references(self):
        tags={"a":["latest"],"b":["rollback"],"c":["tag1","tag2"]}
        data=tags,dict(a="3",b="2",c="1")
        with patch.object(retain,"inventory",side_effect=[data,data,({"a":["latest"],"b":["rollback"]},{})]), \
             patch.object(retain,"containers",return_value=set()), \
             patch.object(retain,"docker",return_value=["a true healthy"]) as cli:
            retain.process("gateway",apply=True)
            cli.assert_called_with("image","rm","--no-prune","llm-gateway-gateway:tag1","llm-gateway-gateway:tag2")

    def test_unhealthy_and_changed_inventory_stop(self):
        data={"a":["latest"],"b":["rollback"],"c":["tag"]},dict(a="3",b="2",c="1")
        for status in ["a true unhealthy","old true healthy","a true healthy"]:
            with patch.object(retain,"inventory",side_effect=[data,({}, {})]), \
                 patch.object(retain,"containers",return_value=set()), \
                 patch.object(retain,"docker",return_value=[status]) as cli:
                with self.assertRaises(RuntimeError):
                    retain.process("gateway",apply=True)
                self.assertEqual(cli.call_count,1)

    def test_backup_before_build_and_dry_run(self):
        data={"sha256:123456789012":["latest"]}, {"sha256:123456789012":"1"}
        with patch.object(retain,"inventory",return_value=data), \
             patch.object(retain,"containers",return_value=set()), \
             patch.object(retain,"docker",return_value=["sha256:123456789012 true running"]) as cli:
            retain.process("runner-controller")
            cli.assert_not_called()
            retain.process("runner-controller",save_current=True)
            cli.assert_called_with("image","tag","sha256:123456789012","llm-gateway-runner-controller:rollback-123456789012")

    def test_keep_one_and_containerd_manifest_match(self):
        tags = {"sha256:manifestlatest": ["latest"], "sha256:prev": ["rollback-prev"]}
        created = {"sha256:manifestlatest": "2026-12-25T14:40:00Z", "sha256:prev": "2026-12-25T10:00:00Z"}
        self.assertEqual(retain.plan(tags, created, set(), keep_count=1), (["sha256:manifestlatest"], ["sha256:prev"]))
        data = (tags, created)
        running_line = "sha256:platformchild llm-gateway-runner-controller true running 2026-12-25T14:41:00Z"
        with patch.object(retain, "inventory", side_effect=[data, data, ({"sha256:manifestlatest": ["latest"]}, {})]), \
             patch.object(retain, "containers", return_value=set()), \
             patch.object(retain, "docker", return_value=[running_line]) as cli:
            retain.process("runner-controller", apply=True, keep_count=1)
            cli.assert_called_with("image", "rm", "--no-prune", "llm-gateway-runner-controller:rollback-prev")

    def test_prune_dangling_and_cache(self):
        with patch.object(retain, "docker") as cli:
            retain.prune_dangling_and_cache("8GB")
            cli.assert_any_call("image", "prune", "--force")
            cli.assert_any_call("builder", "prune", "--reserved-space", "8GB", "--force")
