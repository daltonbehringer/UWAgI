import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class OfflineTestCase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.tmp = Path(self.directory.name)
        for name in ("socket", "create_connection"):
            guard = patch.object(socket, name, side_effect=AssertionError("Network is disabled in tests"))
            guard.start()
            self.addCleanup(guard.stop)
