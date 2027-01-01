from unittest import TestCase

import test_mcp
from engine.panel_broadcast import Bound,cover,distributor


def circuit(name,rail,chain):
    contacts=[]
    for j,key in enumerate(chain):
        contacts.append(dict(id=name+'.'+str(j),left=name+str(j),right=name+str(j+1),drive=key,owner=key,kind='no'))
    return contacts,dict(signal=name,source=name+'0',request=name+str(len(chain)),supply=rail,
                         reset=None,branches={'SET':[x['id']for x in contacts]})


def check_load(mask):
    before,drive=circuit('DRIVE','A',['S'])
    inner,feedback=circuit('KNOWN','C',['A'])
    after,out=circuit('LOAD','B',mask+['S'])
    return Bound({},dict(circuits=[drive,feedback,out],coils=[],
          wire_contacts=before+inner+after,supply_map={n:dict(found=True,domain='DC24') for n in ('A','B','C')}))


class DistributionTests(TestCase):
    def test_change_only_on_source_loss(self):
        for mask,state in (([],'different'),(['A'],'independent'),(['KNOWN'],'settled')):
            with self.subTest(mask=mask):
                item=check_load(mask).candidate('S')
                result=item['proofs']['B']['A']
                self.assertEqual(result['level'],state)
                self.assertEqual(item['independent']['pickups'],1 if state=='independent' else 2)
                if state=='different':
                    self.assertFalse(result['counterexample']['A'])
                if state=='settled':
                    self.assertTrue(result['transient']['KNOWN'])

    def test_two_individually_masked_changes_may_fail_jointly(self):
        # Parallel branches X(NC), Y(NC), V(NO). If V drops, both NC
        # branches close. Moving just one coil from V to P cannot be seen
        # at the output, while moving both loses the entire circuit.
        parts=[dict(id=x,left='a',right='b',drive=x,owner=x,kind='nc' if x!='V' else 'no')
               for x in ('X','Y','V')]
        coils=[dict(id=x,driver=x,supply='V',invert=False) for x in ('X','Y')]
        branch=dict(signal='LOAD',source='a',request='b',supply='B',reset=None,branches={'SET':['X','Y','V']})
        probe=Bound({},dict(circuits=[branch],coils=coils,wire_contacts=parts,supply_map={}))
        keys={('LOAD','SET')}
        for x in ('X','Y'):
            self.assertEqual(probe.prove({(x,'B'):'P'},keys)['level'],'independent')
        result=probe.prove({('X','B'):'P',('Y','B'):'P'},keys)
        self.assertEqual(result['level'],'different')
        self.assertFalse(result['counterexample']['V'])
        self.assertTrue(result['counterexample']['P'])

    def test_keep_explicit_factory_throw(self):
        bank=dict(groups={'V':dict(kind='nc',pins=['71X','72X'],side='R',article='aux')},
                  parent='P',role='fast_gap')
        pick=distributor(bank,'A','V',{'pair':['L','N']})
        self.assertEqual((pick['gate'],pick['mechanical'],pick['active']),('no','nc',True))
        self.assertFalse(pick['confirmed'])
        self.assertEqual(pick['return_path'],'N')
        self.assertIsNone(cover({'L':{'A':dict(level='unresolved')}},{'independent'}))
