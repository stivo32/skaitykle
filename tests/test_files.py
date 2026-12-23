# This file has been created with the assistance of an AI tool.
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ltbook import files


class FilesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "new" / "a.json"

    def save(self, failures):
        replace, left = os.replace, [PermissionError()] * failures

        def busy(*arguments):
            if left:
                raise left.pop()
            replace(*arguments)

        with mock.patch.object(files.os, "replace", busy), mock.patch.object(files.time, "sleep"):
            files.save_json(self.path, {"ą": 1})

    def test_file_held_for_a_moment(self):
        self.save(3)
        self.assertEqual(files.load_json(self.path), {"ą": 1})

    def test_file_held_forever(self):
        with self.assertRaises(PermissionError):
            self.save(1000)


if __name__ == "__main__":
    unittest.main()
