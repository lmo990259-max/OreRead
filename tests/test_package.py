"""Regression checks for the public package, version and read-only file boundary."""
from pathlib import Path
import os
import tempfile
import unittest
import importlib.metadata
from oremind import __version__
from orevision.core import decode


class PackagingTests(unittest.TestCase):
    def test_metadata(self):
        self.assertEqual(__version__,importlib.metadata.version("oremind-mcp"))

    def test_sdk_returns_oremind_version(self):
        from oremind.server import create_server
        app=create_server(modules=["calc"])
        self.assertEqual(app._mcp_server.create_initialization_options().server_version,__version__)

    def test_hardlinked_image(self):
        with tempfile.TemporaryDirectory() as base:
            root=Path(base)/"incoming"
            root.mkdir()
            outside=Path(base)/"demo.png"
            outside.write_bytes((Path(__file__).resolve().parents[1]/"examples/vision/curve.png").read_bytes())
            try:
                os.link(outside,root/"linked.png")
            except OSError:
                self.skipTest("Volume cannot create hard links")
            with self.assertRaises(ValueError):
                decode(root,"linked.png")

    def test_fail_closed(self):
        from oremind.server import create_server
        for modules in ([],["read"],["vision"],["other"]):
            with self.subTest(modules=modules), self.assertRaises(ValueError):
                create_server(modules=modules)

    def test_entrypoints(self):
        names = {e.name for e in importlib.metadata.distribution("oremind-mcp").entry_points}
        self.assertTrue({"oreread", "oreread-mcp", "orecalc-mcp", "orevision-mcp",
                         "orevision-viewer", "orecalc-example", "oremind-web", "oremind", "oremind-mcp"} <= names)
