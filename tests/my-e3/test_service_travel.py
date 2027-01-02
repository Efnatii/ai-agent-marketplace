from unittest import TestCase
import test_mcp
from engine.panel_service_travel import observe


def project():
    parts=[]
    coils=[]
    for n,lag in (('A',9),('B',16)):
        parts.append(dict(id=n,driver='ON',article='device',release=lag))
        coils.append(dict(id=n,signal='ON',disagree=0,events=[
          dict(case='s',t=t,conducting=c,reported=c,moved=m)
          for t,c,m in [(0,True,True),(109,False,True),(109+lag,False,False)]]))
    names=['Cancel']
    return dict(
        service_arrivals=dict(rows=[dict(period='s',at=100,settled=109,properties=names,
                 windows=[],issues=['internal'],matched=None)]),
        service_implications=dict(intervals=[dict(period='s',start=100,properties=names,
                 levels={'ON':1},until=109)]),
        service_delivery=dict(subjects=[dict(signal='ON',points=['X','Y'],kind='armature',
                  destinations=['Actuator'],status=True,owners={'A':False,'B':False})],
             rows=[dict(id='Cancel',requested={'ON':False},reference='met',
                  episodes=[dict(period='s',start=100,terminal=True,held=True,open_recipients=[],
                  until=200,signals=[dict(signal='ON',desired=False,first=125,lost=None)])])]),
        bodies=parts,service_energy=dict(coils=coils))


class ReceiverDelay(TestCase):
    def test_last_not_first_contact(self):
        d=project()
        row=observe(d)['rows'][0]
        self.assertEqual((row['gate'],row['terminal']),(109,125))
        self.assertIs(row['receiver'],True)
        d['bodies'][1]['release']=15
        self.assertIs(observe(d)['rows'][0]['receiver'],False)
        d['bodies'].pop()
        self.assertIsNone(observe(d)['rows'][0]['receiver'])

    def test_coil_reacquisition_invalidates_steady_response(self):
        d=project()
        d['service_energy']['coils'][0]['events'].append(
            dict(case='s',t=127,conducting=True,moved=False,reported=True))
        self.assertIs(observe(d)['rows'][0]['receiver'],False)

    def test_contact_without_destination_cannot_prove_delivery(self):
        d=project()
        d['service_arrivals']['rows'][0].update(issues=['recipient'],windows=[dict(signal='ON')])
        d['service_delivery']['subjects'][0].update(kind='contact',destinations=[],status=None)
        d['service_delivery']['rows'][0]['episodes'][0].update(held=None,open_recipients=['ON'])
        result=observe(d)['rows'][0]
        self.assertIs(result['local'],True)
        self.assertIsNone(result['receiver'])
        d['service_delivery']['rows'][0]['episodes'][0]['terminal']=False
        self.assertIs(observe(d)['rows'][0]['local'],False)

    def test_unobserved_second_signal_stays_open(self):
        d=project()
        d['service_delivery']['rows'][0]['requested']['OTHER']=True
        self.assertIsNone(observe(d)['rows'][0]['receiver'])
        d=project()
        d['service_energy']['coils'][0]['events'][0]['moved']=None
        self.assertIsNone(observe(d)['rows'][0]['receiver'])
