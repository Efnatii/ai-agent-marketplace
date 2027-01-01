"""Functional devices must not get credit for untested response times."""
import unittest
import test_mcp
from engine.panel_annunciators import compile_options,sizes
from engine.panel_technology import devices
from engine.panel_physical import exclusive


def shelf():
    keys=['LEFT','RIGHT']
    expressions={'STRAY':'LEFT & RIGHT','STOPPED':'~LEFT & ~RIGHT',
                 'OPEN':'LEFT & ~RIGHT','CLOSED':'RIGHT & ~LEFT'}
    m=dict(logic={k:dict(title=k,refs=['REF'],expr=expr,role='indicator',supply='POWER',domain='AC220IT')
                  for k,expr in expressions.items()},
           inputs={q:dict(kind='feedback',sensing='SUB',contact_resource='MECH_'+q) for q in keys},
           resources={},arcs=[],settings={},order=list(expressions),duties={},external={},
           owners={'logic.'+k:['OBSERVE'] for k in expressions})
    m['inputs']['POWER']=dict(kind='supply',default=False)
    for k in keys:
        m['resources']['MECH_'+k]=dict(id='MECH_'+k,article='UNVERIFIED',category='feedback',
            require=dict(duty='SUB',mount=k,kind='open' if k=='LEFT' else 'closed'),
            contact_sets=[dict(common='11',nc='12',no='14')])
    bank=exclusive(m)[0]
    bank.update(passed=True,contacts=keys)
    pack=dict(shared_lamps=[bank],supply_map={'POWER':dict(found=True,domain='AC220IT',pair=['L','N'])},
              wire_contacts=[dict(drive=k,id=k) for k in keys],bodies=[],scenarios=[
                 dict(id='EVAL',trace=[dict(t=0,delta=dict(POWER=True,LEFT=True)),
                                       dict(t=7,delta=dict(RIGHT=True)),
                                       dict(t=10,delta=dict(RIGHT=False)),
                                       dict(t=12,delta={}),
                                       dict(t=13,delta=dict(RIGHT=True)),
                                       dict(t=18,delta={}),dict(t=19,delta={'POWER':False})],
                      checks=[dict(t=t,expr=k,passed=True,state={k:True})
                              for t,k in [(0,'OPEN'),(7,'STRAY'),(12,'OPEN'),(18,'STRAY'),(19,'OPEN')]])])
    return m,pack


class Annunciation(unittest.TestCase):
    def test_change_at_deadline_and_contact_orientation(self):
        m,pack=shelf()
        d=compile_options(m,pack)
        self.assertEqual(d['applied'],0)
        case=d['options'][0]
        self.assertFalse(case['active'])
        self.assertEqual(case['metrics']['counts'],dict(supply_loss=1,matches=2,too_early=1,startup_unknown=1))
        self.assertEqual(case['modules'][0]['timing']['first']['too_early']['settling'],12)
        self.assertEqual({q['signal']:q['pins'] for q in case['modules'][0]['inputs']},
                         dict(LEFT=['11','12'],RIGHT=['11','14']))
        self.assertEqual(case['metrics']['truths'],4)
        self.assertIn('feedback_evidence',case['blockers'])

    def test_shared_feedback_and_external_sink_are_off_limits(self):
        m,pack=shelf()
        pack['wire_contacts'].append(dict(drive='RIGHT',id='INTERLOCK'))
        self.assertEqual(compile_options(m,pack)['excluded'][0]['reason'],'shared_feedback')
        m,pack=shelf()
        m['external']['IND']=dict(expression='OPEN')
        self.assertEqual(compile_options(m,pack)['excluded'][0]['reason'],'protected_sink')
        m['external'].clear()
        m['logic']['OPEN']['critical']=True
        self.assertFalse(compile_options(m,pack)['options'])

    def test_multiple_single_failure_limits(self):
        front=sizes(devices()['annunciators'][0]['faces'],18,3,4)
        self.assertEqual([x['devices']for x in front[:2]],[2,2])
        self.assertEqual([x['simultaneous_loss'] for x in front[:2]],[10,9])
        self.assertEqual(front[-1]['simultaneous_loss'],1)
        for option in front:
            self.assertEqual(sum(q[1] for q in option['arrangement']),18)
            self.assertTrue(all(k>=n*4 for k,n in option['arrangement']))
