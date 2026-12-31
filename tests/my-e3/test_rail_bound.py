from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_rail_bound import lower_bound
from engine.panel_retries import explain


def contact(code,no,nc,co,mm):
    return dict(article=code,groups=[('1',None,'4')]*no+[('1','2',None)]*nc+[('1','2','4')]*co,mm=mm)


def request(key,want,codes):
    return dict(supply='L',required=want,key=key,considered=[dict(code=k,denied=[])for k in codes])


class RelaxedLength(unittest.TestCase):
    def test_mcp_selects_one_mount_report_by_ref(self):
        from unittest.mock import patch
        from engine import panel_reader
        b=dict(build=9,revision=3,identity='id',results={'mountings':[{'id':'A'},{'id':'B'}]})
        with patch.object(panel_reader,'select',return_value=b):
            r=panel_reader.browse('system',dict(name='Demo',mode='mount',ref='B'))
            self.assertEqual(r['items'],[{'id':'B'}])
            self.assertFalse(r['construction_approval'])
            with self.assertRaises(ValueError):
                panel_reader.browse('system',dict(name='Demo',mode='normal',ref='B'))

    def test_incomplete_card_can_contribute_to_combination(self):
        items={'A':contact('A',1,0,0,4),'B':contact('B',0,1,0,4),'C':contact('C',0,0,1,15)}
        q=request('1',{'no':1,'nc':1},items)
        r=lower_bound({},[q],items,8)
        self.assertEqual(r['lower_mm'],8)
        self.assertFalse(r['ruled_out'])

    def test_changeover_needs_same_pole_and_each_bank_its_own_body(self):
        items={'A':contact('A',3,2,0,4),'C':contact('C',0,0,3,15)}
        q=[request(str(n),{'co':2},items)for n in range(2)]
        r=lower_bound({},q,items,29.999)
        self.assertEqual((r['lower_mm'],r['deficit_mm']),(30,.001))
        self.assertTrue(r['ruled_out'])
        self.assertFalse(r['physical_approval'])
        _,_,permit,details=explain('contract_results',{'kind':'mount_span'},
                                  {'packing':{'fixed_banks':r,'available_mm':29.999}},None,{})
        self.assertIsNone(permit)
        self.assertEqual(details['fixed_banks']['required_mm'],30)

    def test_unknown_does_not_make_an_impossibility_claim(self):
        items={'A':contact('A',0,0,1,None),'C':contact('C',0,0,3,15)}
        r=lower_bound({},[request('x',{'no':4},items)],items,25)
        self.assertEqual(r['unknown_codes'],['A'])
        self.assertFalse(r['ruled_out'])

    def test_socket_is_not_added_to_device(self):
        items={'A':contact('A',0,0,1,15)}
        d={'bases':[dict(article='A',socket='D',pitch_mm=19)]}
        r=lower_bound(d,[request('x',{'co':2},items)],items,38)
        self.assertEqual(r['lower_mm'],38)
        self.assertFalse(r['ruled_out'])

    def test_grid_lock_is_respected_but_optional_lag_is_relaxed(self):
        items={'A':contact('A',0,0,1,6),'C':contact('C',0,0,1,15)}
        q=request('1',{'no':1},items)
        q['considered'][0].update(denied=['voltage'])
        q['considered'][1].update(denied=['make_ms'])
        r=lower_bound({},[q],items,12)
        self.assertEqual((r['lower_mm'],r['uncovered']),(15,[]))
