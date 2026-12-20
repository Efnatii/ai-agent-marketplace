import json
from pathlib import Path
import runpy
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fl_studio_mcp.utils import connection as link  # noqa: E402


class TestProtocol(unittest.TestCase):
    def setUp(self):
        self.outgoing = []
        self.steps = {}
        self.edits = []
        self.nonce = b"012345abcdef"
        mods = {key: types.SimpleNamespace() for key in
                "device channels patterns midi general mixer playlist plugins transport".split()}
        self.mods = mods
        mods["channels"].channelCount = lambda *_: 1
        mods["channels"].getGridBit = lambda ch, n, _: n in self.steps
        mods["channels"].getChannelName = lambda *_: "Piano"
        mods["channels"].setGridBit = lambda ch, n, *a: self.steps.setdefault(n, [60, 100])
        mods["channels"].setStepParameterByIndex = self.put
        mods["channels"].getCurrentStepParam = lambda ch, n, param, _: self.steps[n][param]
        mods["patterns"].patternNumber = lambda: 1
        mods["patterns"].patternCount = lambda: 1
        mods["patterns"].getPatternLength = lambda _: 384
        mods["general"].safeToEdit = lambda: True
        mods["general"].getVersion = lambda: 45
        mods["general"].getRecPPQ = lambda: 96
        mods["transport"].isPlaying = lambda: False
        mods["transport"].isRecording = lambda: False
        mods["device"].midiOutSysex = self.outgoing.append
        mods["device"].getName = lambda: "FL Studio MCP"
        mods["device"].getPortNumber = lambda: 1
        mods["device"].isAssigned = lambda: True
        with patch.dict(sys.modules, mods):
            self.host = runpy.run_path(str(ROOT / "controller/device_FLStudioMCP.py"))
        self.host["OnInit"]()
        self.ctx = self.host["_snapshot"]()

    def put(self, ch, pattern, step, param, value, use_global):
        self.edits.append((step, param))
        self.steps[step][param] = value

    def send(self, msg):
        e = types.SimpleNamespace(status=240, sysex=msg, handled=False)
        self.host["OnMidiIn"](e)
        return e.handled

    def push(self, action, params):
        return link.frames(action, params, self.ctx, self.nonce)

    def result(self):
        receiver = link.Response(self.nonce)
        return [receiver.push(block) for block in self.outgoing][-1]

    def test_reject_missing_or_ambiguous_ports(self):
        for options in ([], ["loopMIDI", "Microsoft GS Wavetable Synth"], ["FL Studio MCP 0", "FL Studio MCP 1"],
                        ["My FL Studio MCP 0"], ["FL Studio MCP aux"]):
            with self.assertRaises(link.BridgeError):
                link.choose(options)
        self.assertEqual(link.choose(["General", "FL Studio MCP 10"]), 1)

    def test_handshake(self):
        request = self.push("status", {})[0]
        self.assertTrue(self.send(request))
        self.assertEqual(self.result()["version"], link.VERSION)
        self.assertEqual(self.result()["context"], self.ctx)
        self.assertIsNone(link.Response(self.nonce).push(request))
        self.assertTrue(self.send(self.outgoing[0]))
        self.assertEqual(len(self.outgoing), 1)
        self.assertFalse(self.send(b"\xf0\x7dother\xf7"))

    def test_multipart_once(self):
        notes = [[s, 48 + s % 20, 93] for s in range(118)]
        blocks = self.push("channels.addPitches", dict(channel=0, target_pattern=1, notes=notes))
        self.assertGreater(len(blocks), 1)
        self.send(blocks[-1])
        self.assertFalse(self.edits)
        for packet in blocks + blocks:
            self.send(packet)
        self.assertEqual(self.result()["notes"], notes)
        self.assertEqual(len(self.edits), len(notes)*2)
        self.assertGreater(len(self.outgoing), 1)
        receiver = link.Response(self.nonce)
        with self.assertRaises(link.BridgeError):
            receiver.push(self.outgoing[1])

    def test_new_project_blocks_mutation(self):
        self.host["OnProjectLoad"](100)
        self.send(self.push("channels.addPitches", dict(channel=0, target_pattern=1, notes=[[0,64,99]]))[0])
        with self.assertRaisesRegex(link.BridgeError, "changed"):
            self.result()
        self.assertFalse(self.edits)

    def test_collision_preflight(self):
        self.steps[12] = [65, 93]
        self.send(self.push("channels.addPitches", dict(channel=0, target_pattern=1,
                                                        notes=[[1,64,99],[12,70,110]]))[0])
        with self.assertRaisesRegex(link.BridgeError, "overlap"):
            self.result()
        self.assertEqual(self.steps, {12:[65,93]})

    def test_stale_packet(self):
        other = link.Response(b"aaaaaaaaaaaa")
        self.send(self.push("status", {})[0])
        self.assertIsNone(other.push(self.outgoing[0]))
        self.assertFalse(self.edits)

    def test_bad_parameters(self):
        with self.assertRaises(ValueError):
            self.push("channels.setVolume", {"volume": float("nan")})
        with self.assertRaises(ValueError):
            self.push("channels.setName", {"name": "A"*50000})
        self.assertFalse(self.edits)

    def test_missing_or_multiple_hosts(self):
        for pids in ([], [100, 200]):
            with patch.object(link, "hosts", return_value=pids):
                self.assertFalse(link.get_connection().status()["connected"])

    def test_negative_response_is_error(self):
        payload = json.dumps({"success": False, "error": "host failure"}).encode()
        with self.assertRaisesRegex(link.BridgeError, "host failure"):
            link.Response(self.nonce).push(link.HEADER+b"R"+self.nonce+b"\0\1"+payload+b"\xf7")


if __name__ == "__main__":
    unittest.main()
