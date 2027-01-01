from unittest import TestCase
import test_mcp
from engine.panel_group_contacts import choices,interlock_pairs,rating,refine,verify


class ContactSet(TestCase):
    @staticmethod
    def parts():
        parts=[dict(id=k,dc=True,coil_v=24,make_ms=60,open_ms=80,amps=16,
                    command='call'+k,poles=[dict(left=k+i,right='out'+i)for i in ('L','N')])
               for k in ('Left','Right')]
        loads=[dict(id=k,left=k+'a',right=k+'b',kind=kind) for k,kind in
               zip(('allow','control','alarm'),('no','no','nc'))]
        return parts,loads

    def test_two_mirror_paths_are_not_independent_sensors(self):
        parts,loads=self.parts()
        card=next(x for x in choices() if x['article']=='277050+276425')
        wires=refine(card,parts,loads,2)
        self.assertEqual([len(q['wires'])for q in wires],[4,4,2])
        proof=verify(parts,wires)
        self.assertTrue(proof['equivalent'])
        self.assertEqual((proof['unsafe_signals'],proof['blind']),(0,2))
        self.assertGreater(proof['unsafe_common'],0)
        self.assertTrue(any(q['module']=='276425'and q['unsafe']for q in proof['common']))

    def test_independent_changeover_groups_count_both_polarities(self):
        parts,loads=self.parts()
        cards={c['article']:c for c in choices()}
        self.assertTrue(rating(cards['106371'],parts,loads)['matched'])
        self.assertIn('mirror_count',rating(cards['LP1K1201BD3'],parts,loads)['blocks'])
        self.assertIn('closing',rating(cards['LC1D18BD'],parts,loads)['blocks'])
        self.assertIn('mirror_count',rating(cards['106371'],parts,loads+[loads[0]])['blocks'])

    def test_mirror_protects_closing_without_indicating_every_weld(self):
        parts,loads=self.parts()
        card=next(x for x in choices() if x['article']=='106371')
        refined=refine(card,parts,loads)
        self.assertEqual(len({(p['device'],k)for q in refined for p in q['wires']for k in p['pins']}),12)
        proof=verify(parts,refined)
        self.assertTrue(proof['equivalent'])
        self.assertEqual((proof['unsafe_welds'],proof['blind']),(0,2))
        self.assertGreater(proof['unsafe_signals'],0)
        refined[0]['wires'][0]['right']=refined[0]['right']
        self.assertFalse(verify(parts,refined)['equivalent'])

    def test_nominal_positions_come_from_the_plant_only(self):
        from engine.panel_service_groups import continuity,sources
        parts,loads=self.parts()
        for k,h in enumerate(parts):h['gate']='g'+str(k)
        card=next(x for x in choices() if x['article']=='106371')
        wires=refine(card,parts,loads)
        samples=[dict(t=t,value=dict(gates={'g0':a,'g1':b},signals={'LOW':low}))
                 for t,a,b,low in [(0,False,False,True),(36,True,True,False)]]
        case=dict(id='FIELD',title='Group',field=True,separation=samples[:1])
        path=dict(source=dict(run='FIELD',command='END',button='END_CMD'),title='Both',separation=samples)
        chosen,=sources(dict(cases=[case,dict(id='CMD',field=False)],paths=[path]))
        self.assertEqual(chosen['samples'],samples)
        rows=continuity(parts,wires,'LOW',chosen['samples'])
        self.assertEqual([(r['t'],r['matched']) for r in rows],[(0,True),(36,True)])
        self.assertEqual([q['actual'] for q in rows[1]['paths']],[False,False,True])
        self.assertEqual([q['actual'] for q in rows[0]['paths']],[True,True,False])
        with self.assertRaises(ValueError):
            continuity(parts,[*wires,wires[0]],'LOW',samples)

    def test_mechanical_interlock_follows_both_output_nodes(self):
        parts,_=self.parts()
        card=next(x for x in choices() if x['article']=='106371')
        groups=[dict(card=card,selected=card['article'],role=kind+'_separated',members=[p])
                for kind,p in zip(['work','cold'],parts)]
        net=dict(arcs=[dict(kind='contactor',device=x['id'],right=p['right'])for x in parts for p in x['poles']])
        pair,=interlock_pairs(groups,net)
        self.assertEqual(pair['article'],'281197')
        self.assertFalse(pair['weld_credit'])
        net['arcs'].append(dict(kind='contactor',device='Third',right='outL'))
        self.assertFalse(interlock_pairs(groups,net))
        net['arcs'].pop()
        parts[0]['poles'][1]['right']='otherN'
        self.assertFalse(interlock_pairs(groups,net))
