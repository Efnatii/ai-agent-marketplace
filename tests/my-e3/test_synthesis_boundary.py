"""The plate, the electrical model and the search share one immutable input."""
from pathlib import Path
from unittest.mock import patch
import unittest
import test_mcp

from engine.panel import engine_hash
from engine.panel_solve import solve_single
from engine.common import digest
from test_synthesis_space import rack


class Boundary(unittest.TestCase):
    def test_layout_hash_is_narrow_and_full_hash_always_tracks_changes(self):
        read=Path.read_bytes
        logic=engine_hash(geometry=False)
        both=engine_hash()
        for change in ('wireways.json','panel_passage.py','panel_mount.py','mcb-profiles.json',
                       'data-couplers.json','line-detectors.json','switch-groups.json'):
            def delta(file):
                return read(file)+(b'changed' if file.name==change else b'')
            with patch.object(Path,'read_bytes',delta):
                self.assertNotEqual(engine_hash(),both)
                self.assertEqual(engine_hash(geometry=False)==logic,change in ('wireways.json','panel_passage.py'))

    def test_fresh_verification_always_recomputes_logic(self):
        spec,_,_=rack()
        contract=dict(kind='mount_span',id=spec['contract'],rails_source=spec['sha256'])
        intent=dict(contracts=[contract],space_studies=[dict(study=spec)])
        with patch('engine.panel_solve._electrical',return_value=({}, {}, {}))as call:
            output=solve_single(intent)
            self.assertEqual(call.call_count,1)
            self.assertEqual(output[2]['calculation_stamp']['intent'],digest(intent))
            self.assertIn('installation',output[2])
            self.assertFalse(output[0]['installation']['approval'])
