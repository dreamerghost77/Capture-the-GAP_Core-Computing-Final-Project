"""첨부 XLS 전체 변환 결과와 앱 시간표 입력의 핵심 경계 조건 검증."""
import copy
import hashlib
from pathlib import Path
import unittest
from snu_catalog import load_catalog,search_courses,timetable,refresh_catalog
from import_catalog_xls import parse_meetings,parse_room

ROOT=Path(__file__).parent


class XLSCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=load_catalog()

    def test_every_source_row_and_status_preserved(self):
        c=self.catalog
        self.assertEqual(c['source_file']['data_rows'],8654)
        self.assertEqual(len(c['courses']),8654)
        self.assertEqual(len({x['id'] for x in c['courses']}),8654)
        self.assertEqual(c['statistics']['statuses'],{'설강':7760,'폐강대상':894})
        self.assertEqual(sum(len(x['meetings']) for x in c['courses']),8030)
        self.assertEqual(c['statistics']['without_time'],3216)
        self.assertEqual(c['statistics']['with_session_options'],76)
        self.assertEqual(c['source_file']['sha256'],hashlib.sha256((ROOT/'data/course_source_2026_2.xls').read_bytes()).hexdigest())

    def test_source_slot_pairing_and_missing_time_preserved(self):
        import re
        for c in self.catalog['courses']:
            if not c['raw_time']:
                self.assertFalse(c['meetings']);continue
            times=c['raw_time'].split('/')
            rooms=c['raw_room'].split('/') if c['raw_room'] else ['']*len(times)
            self.assertEqual(len(times),len(c['meetings']))
            for raw_time,raw_room,meeting in zip(times,rooms,c['meetings']):
                parts=re.fullmatch(r'([월화수목금토일])\((\d{2}:\d{2})~(\d{2}:\d{2})\)',raw_time).groups()
                self.assertEqual((meeting['weekday'],meeting['start'],meeting['end']),('월화수목금토일'.index(parts[0]),parts[1],parts[2]))
                self.assertEqual(meeting['raw_room'],raw_room.strip())

    def test_user_course_computing_core(self):
        c=self.catalog['_by_id']['2026-2-F37.204-002']
        self.assertEqual((c['title'],c['professor']),('컴퓨팅 핵심: 컴퓨터로 생각하기','우현제'))
        self.assertEqual([(m['weekday'],m['start'],m['end'],m['room']) for m in c['meetings']],[(4,'10:00','11:50','26-102'),(4,'12:00','13:50','26-102')])

    def test_search_all_courses_and_pagination(self):
        first=search_courses(self.catalog,'',limit=30,page=1,status='설강')
        second=search_courses(self.catalog,'',limit=30,page=2,status='설강')
        self.assertEqual((first['total'],first['matched']),(8654,7760))
        self.assertEqual(len(first['courses']),30)
        self.assertFalse({c['id'] for c in first['courses']}&{c['id'] for c in second['courses']})
        for query in ('컴퓨팅핵심','우현제','F37.204','F37.204002'):
            result=search_courses(self.catalog,query,status='설강')
            self.assertIn('2026-2-F37.204-002',[c['id'] for c in result['courses']])
        self.assertTrue(search_courses(self.catalog,'',college='첨단융합학부')['matched'])
        self.assertTrue(all(c['degree']=='학사' for c in search_courses(self.catalog,degree='학사')['courses']))
        with self.assertRaises(ValueError):search_courses(self.catalog,page=0)

    def test_unset_time_blocks_false_free_time(self):
        unknown=next(c for c in self.catalog['courses'] if not c['meetings'] and c['status']=='설강')
        ids=['2026-2-F31.105-001','2026-2-F31.110-002',unknown['id']]
        r=timetable(self.catalog,ids)
        self.assertTrue(r['pending']);self.assertFalse(r['gaps'])
        r=timetable(self.catalog,ids,overrides={unknown['id']:{'mode':'no_weekly','meetings':[]}})
        self.assertEqual(len(r['gaps']),2)

    def test_explicit_manual_time_adds_real_block(self):
        unknown=next(c for c in self.catalog['courses'] if not c['meetings'] and c['status']=='설강')
        overrides={unknown['id']:{'mode':'custom','meetings':[{'weekday':0,'start':'11:20','end':'12:00','room':'25-104'}]}}
        r=timetable(self.catalog,['2026-2-F31.105-001',unknown['id']],overrides=overrides)
        self.assertFalse(r['pending']);self.assertEqual(r['gaps'][0]['minutes'],30)
        self.assertTrue(r['gaps'][0]['next']['manual'])
        self.assertFalse(self.catalog['_by_id'][unknown['id']]['meetings'])
        with self.assertRaises(ValueError):timetable(self.catalog,[unknown['id']],overrides={unknown['id']:{'mode':'custom','meetings':[]}})

    def test_gap_must_be_strictly_longer_than_twenty_minutes(self):
        ids=['2026-2-F31.105-001','2026-2-F31.110-002']
        for duration in (0,1,10,19,20,21,30):
            with self.subTest(duration=duration):
                start=10*60+duration
                overrides={ids[0]:{'mode':'custom','meetings':[{'weekday':0,'start':'09:00','end':'10:00','room':'25-101'}]},
                           ids[1]:{'mode':'custom','meetings':[{'weekday':0,'start':f'{start//60:02d}:{start%60:02d}','end':'12:00','room':'24-207'}]}}
                result=timetable(self.catalog,ids,overrides=overrides)
                self.assertEqual(result['gap_threshold_minutes'],20)
                self.assertEqual([g['minutes'] for g in result['gaps']], [duration] if duration>20 else [])
                self.assertEqual(len(result['meetings']['0']),2)

    def test_practice_options_are_chosen_not_all_added(self):
        # 명시적인 합성 강좌로 실습반 선택 원칙을 독립 검증한다.
        c=copy.deepcopy(self.catalog['_by_id']['2026-2-F37.204-002'])
        c['meetings'],c['session_options'],_=parse_meetings('월(09:00~09:50)/화(10:00~10:50)/수(11:00~11:50)','26-102/26-102/26-102','이론/실습반1/실습반2')
        fixture={'courses':[c]}
        r=timetable(fixture,[c['id']]);self.assertEqual(r['pending'][0]['kind'],'session_choice')
        r=timetable(fixture,[c['id']],session_choices={c['id']:'실습반2'})
        self.assertFalse(r['pending']);self.assertFalse(r['meetings']['1']);self.assertEqual(len(r['meetings']['2']),1)
        with self.assertRaises(ValueError):timetable(fixture,[c['id']],session_choices={c['id']:'실습반9'})

    def test_overlapping_same_course_not_cross_course_conflict(self):
        c=copy.deepcopy(self.catalog['_by_id']['2026-2-F37.204-002'])
        c['meetings'],c['session_options'],_=parse_meetings('월(09:00~09:50)/월(09:00~09:50)','26-102/26-101','이론/실습')
        r=timetable({'courses':[c]},[c['id']])
        self.assertFalse(r['conflicts']);self.assertEqual(len(r['meetings']['0']),1)
        self.assertFalse(r['meetings']['0'][0]['location_known'])

    def test_missing_room_cannot_become_walking_node(self):
        first=copy.deepcopy(self.catalog['_by_id']['2026-2-F31.105-001'])
        first['meetings'][0].update(room='',node_label='',location_known=False)
        second=self.catalog['_by_id']['2026-2-F31.110-002']
        r=timetable({'courses':[first,second]},[first['id'],second['id']])
        self.assertFalse(r['gaps'][0]['applicable']);self.assertTrue(r['gaps'][1]['applicable'])

    def test_campus_and_annotation(self):
        self.assertEqual(parse_room('#12-102(무선랜제공)')['node_label'],'연건 12동 102호')
        self.assertEqual(parse_room('*102-102-218')['node_label'],'평창 102-102동 218호')
        self.assertEqual(parse_room('500-D-326')['node_label'],'500동 D-326호')
        self.assertFalse(parse_room('  ')['location_known'])
        with self.assertRaises(ValueError):parse_meetings('월(09:00~09:50)/수(09:00~09:50)','24-209','이론/이론')

    def test_do_not_overwrite_xls_with_legacy_partial_refresh(self):
        with self.assertRaisesRegex(ValueError,'XLS'):
            refresh_catalog()


if __name__=='__main__':unittest.main()
