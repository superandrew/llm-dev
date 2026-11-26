import json
import subprocess
import unittest
from unittest.mock import Mock

from llmdev.factory_web import Factory, FactoryError


class FactoryWebTests(unittest.TestCase):
    def setUp(self):
        self.run = Mock()
        self.factory = Factory("/factory", self.run)

    def response(self, result):
        return subprocess.CompletedProcess([], 0, json.dumps({"ok": True, "result": result}))

    def test_overview_reads_registered_projects_and_requests(self):
        self.run.side_effect = [self.response([{"id": "demo", "root": "/demo"}]),
                                self.response([{"id": "r-1", "project": "demo"}])]
        overview = self.factory.overview()
        self.assertEqual(overview["projects"], [{"id": "demo"}])
        self.assertEqual(overview["requests"], [{"id": "r-1", "project": "demo"}])

    def test_create_passes_text_as_data(self):
        self.run.return_value = self.response({"id": "r-1"})
        self.factory.action({"action": "create", "project": "demo",
                             "title": "--help", "text": "Build a feature"})
        self.assertEqual(self.run.call_args.args[0], [
            "/factory", "--project", "demo", "request", "create",
            "--title=--help", "--text=Build a feature"
        ])

    def test_approval_pins_delivery_revision_and_version(self):
        revision = "a" * 40
        self.run.return_value = self.response({})
        self.factory.action({"action": "approve", "project": "demo", "id": "r-1",
                             "delivery": "d-1", "revision": revision, "version": 4})
        self.assertEqual(self.run.call_args.args[0][-6:],
                         ["r-1", "d-1", "--revision", revision, "--expect-version", "4"])

    def test_stale_version_is_reported_as_conflict(self):
        self.run.return_value = subprocess.CompletedProcess(
            [], 3, '{"ok": false, "error": {"message": "Stale request"}}'
        )
        with self.assertRaises(FactoryError) as failure:
            self.factory.action({"action": "answer", "project": "demo", "id": "r-1",
                                 "version": 1, "answer": "Continue"})
        self.assertEqual(failure.exception.status, 409)

    def test_invalid_identifier_is_rejected_before_running_cli(self):
        with self.assertRaises(FactoryError):
            self.factory.action({"action": "brief", "project": "../demo", "id": "r-1"})
        self.run.assert_not_called()
