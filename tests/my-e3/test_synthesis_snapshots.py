"""One source sweep per boundary, even with multiple revisions."""
from unittest.mock import patch

import test_mcp
from engine import storage as st, panel, panel_jobs


class ControlledRead(test_mcp.LocalCase):
    def test_pinned_head_not_a_historical_revision(self):
        st.create('Meter',{'x':1})
        _,tag=panel.read('Meter')
        with st.opened('Meter',True) as db:
            st.append(db,1,{'x':2},'Changed')
            with self.assertRaisesRegex(ValueError,'При запуске'):
                st.start(db,1,{},expected_head=tag['fingerprint'])
            with self.assertRaisesRegex(ValueError,'При запуске'):
                st.start(db,2,{},expected_head=tag['fingerprint'])
            self.assertEqual(db.execute('SELECT count(*) FROM attempt').fetchone()[0],0)
        self.assertEqual(panel.read('Meter',1)[1],tag)
        with self.assertRaisesRegex(ValueError,'Stale'):
            panel.read('Meter',1,current_reason='Stale')

    def test_worker_must_revalidate_the_ticket_in_a_fresh_snapshot(self):
        st.create('Meter',dict(profile=panel.PROFILE,kind='assembly'))
        with patch.object(st,'integrity',wraps=st.integrity) as scan:
            ticket=panel_jobs.incoming('Meter')
            self.assertEqual(scan.call_count,1)
            with self.assertRaisesRegex(ValueError,'передачи задания'):
                panel_jobs.execute(dict(ticket,fingerprint='x'*64))
            self.assertEqual(scan.call_count,2)
        with st.opened('Meter') as db:
            self.assertEqual(st.status(db,ticket['token'])['state'],'error')
            self.assertEqual(db.execute('SELECT count(*) FROM build').fetchone()[0],0)

    def test_invalid_prior_row_still_rejected(self):
        st.create('Meter',dict(x=1))
        with st.opened('Meter',True) as db:
            st.append(db,1,dict(x=2),'Changed')
            db.execute("UPDATE revision SET note='tampered' WHERE id=1")
        with self.assertRaisesRegex(ValueError,'Внешнее изменение'):
            panel.read('Meter',2,current_reason='Stale')
