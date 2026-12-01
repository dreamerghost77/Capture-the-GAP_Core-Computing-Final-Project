"""Personal blocks must participate in gaps/conflicts without inventing locations."""
import copy
import unittest

from snu_catalog import load_catalog,timetable


class PersonalEventTests(unittest.TestCase):
    def setUp(self):
        self.catalog=load_catalog()
        self.ids=['2026-2-F31.105-001','2026-2-F31.110-002','2026-2-M1419.001800-001']
        self.event={'id':'lunch','title':'점심','weekdays':[0,2],'start':'11:20','end':'11:40','kind':'lunch','room':'','place_id':''}

    def test_lunch_repeats_and_splits_gaps_without_claiming_an_unknown_location(self):
        result=timetable(self.catalog,self.ids,personal_events=[self.event])
        self.assertEqual(len(result['selected_courses']),3)
        self.assertEqual(result['personal_events'],[self.event])
        self.assertFalse(result['pending'])
        for day in (0,2):
            gaps=[g for g in result['gaps'] if g['weekday']==day]
            self.assertEqual([g['minutes'] for g in gaps],[30,50,105])
            self.assertFalse(gaps[0]['applicable']);self.assertFalse(gaps[1]['applicable'])
            self.assertTrue(gaps[2]['applicable'])
            personal=[m for m in result['meetings'][str(day)] if m.get('kind')=='personal']
            self.assertEqual(len(personal),1)
            self.assertEqual(personal[0]['title'],'점심')
            self.assertFalse(personal[0]['location_known'])
        self.assertEqual(len(timetable(self.catalog,self.ids)['gaps']),4)

    def test_location_is_an_explicit_anchor_and_source_objects_are_unchanged(self):
        event=dict(self.event,place_id='snapshot:snu-63',room='63동 학생회관')
        original=copy.deepcopy(event)
        result=timetable(self.catalog,self.ids,personal_events=[event])
        self.assertTrue(all(g['applicable'] for g in result['gaps']))
        lunch=result['gaps'][0]['next']
        self.assertEqual(lunch['node_label'],'snapshot:snu-63')
        self.assertEqual(event,original)
        self.assertNotIn('personal',str(self.catalog['_by_id'][self.ids[0]]['meetings']))

    def test_private_block_conflicts_are_detected_and_other_days_are_preserved(self):
        event=dict(self.event,weekdays=[0],start='10:30',end='11:30')
        result=timetable(self.catalog,self.ids,personal_events=[event])
        self.assertTrue(result['conflicts'])
        self.assertFalse([g for g in result['gaps'] if g['weekday']==0])
        self.assertEqual(len([g for g in result['gaps'] if g['weekday']==2]),2)

    def test_personal_only_timetables_work(self):
        first=dict(self.event,weekdays=[6],start='09:00',end='10:00',room='26-102')
        second=dict(first,id='dinner',title='다음 약속',start='11:00',end='12:00')
        result=timetable(self.catalog,[],personal_events=[first,second])
        self.assertEqual(len(result['gaps']),1)
        self.assertEqual(result['gaps'][0]['minutes'],60)
        self.assertEqual(result['selected_courses'],[])
        self.assertEqual(result['gaps'][0]['weekday'],6)

    def test_event_validation_does_not_accept_bad_days_or_reversed_times(self):
        invalid=[dict(self.event,weekdays=[]),dict(self.event,weekdays=[True]),dict(self.event,weekdays=[0,0]),dict(self.event,start='12:00',end='11:00'),dict(self.event,title=' '),dict(self.event,id='bad:id')]
        for event in invalid:
            with self.subTest(event=event),self.assertRaises(ValueError):
                timetable(self.catalog,self.ids,personal_events=[event])
        with self.assertRaises(ValueError):timetable(self.catalog,self.ids,personal_events=[self.event,self.event])


if __name__=='__main__':unittest.main()
