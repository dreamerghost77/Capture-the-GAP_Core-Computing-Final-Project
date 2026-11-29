"""공식 자료 정규화·시간표·출처 변경 방어 검증. 예제 HTML은 명시적인 합성 fixture다."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from snu_catalog import (load_catalog,build_catalog,source_course,search_courses,timetable,
                         room_label,parse_official_html,refresh_catalog,SOURCES,minutes)


class CatalogTests(unittest.TestCase):
    def setUp(self):self.catalog=load_catalog(Path(__file__).parent/'data'/'legacy_math_catalog.json')

    def test_real_snapshot_counts_and_provenance(self):
        self.assertEqual(len(self.catalog['courses']),37)
        self.assertEqual(sum(len(c['meetings']) for c in self.catalog['courses']),74)
        self.assertFalse(self.catalog['live_sugang_verified'])
        self.assertTrue(all(c['year']==2026 and c['semester']==2 for c in self.catalog['courses']))
        self.assertTrue(all(c['source_url'].startswith('https://') and '.math.snu.ac.kr/' in c['source_url'] for c in self.catalog['courses']))

    def test_observed_row(self):
        c=next(c for c in self.catalog['courses'] if c['id']=='2026-2-F31.105-002')
        self.assertEqual((c['professor'],c['meetings'][0]['start'],c['meetings'][0]['room']),('김도형','11:00','25-104'))

    def test_search_professor_title_and_room(self):
        self.assertEqual(search_courses(self.catalog,'미적분학')['matched'],3)
        self.assertEqual(search_courses(self.catalog,'김도형')['matched'],1)
        self.assertGreater(search_courses(self.catalog,'24-209')['matched'],0)
        self.assertEqual(search_courses(self.catalog,'없는 강좌')['matched'],0)

    def test_room_letter_and_annex(self):
        self.assertEqual(room_label('500-L301'),'500동 L301호')
        self.assertEqual(room_label('104-1-203'),'104-1동 203호')
        self.assertEqual(room_label('원격수업'),'원격수업')

    def test_actual_timetable_gap(self):
        r=timetable(self.catalog,['2026-2-F31.105-001','2026-2-F31.110-002'])
        self.assertEqual(len(r['gaps']),2)
        for gap in r['gaps']:
            self.assertEqual((gap['start_time'],gap['end_time'],gap['minutes']),('10:50','12:30',100))
            self.assertEqual(gap['previous']['room'],'25-101')
            self.assertEqual(gap['next']['room'],'24-207')

    def test_overlap_not_a_gap(self):
        r=timetable(self.catalog,['2026-2-F31.105-003','2026-2-F31.110-001'])
        self.assertEqual(len(r['conflicts']),2)
        self.assertFalse(r['gaps'])

    def test_no_gap_outside_classes(self):
        self.assertFalse(timetable(self.catalog,[])['gaps'])
        self.assertFalse(timetable(self.catalog,['2026-2-F31.105-001'])['gaps'])

    def test_invalid_and_duplicate_ids(self):
        for ids in (['unknown'],['2026-2-F31.105-001']*2,'not-a-list',[None]):
            with self.assertRaises(ValueError):timetable(self.catalog,ids)

    def test_synthetic_html_parser(self):
        # 검증 전용 합성 HTML. 실제 조회 성공으로 저장하거나 표시하지 않는다.
        html='<h1>2026-2학기 수학 1 강의계획서</h1><table><tr><td>001</td><td>검증용교수</td><td>메일</td><td>연구실</td><td>전화</td><td>월(13:00~13:50) 수(13:00~13:50)</td><td>24-209</td></tr></table>'
        rows=parse_official_html(html,SOURCES[0])
        self.assertEqual(len(rows),1)
        c=source_course(SOURCES[0],rows[0],'test')
        self.assertEqual([m['weekday'] for m in c['meetings']],[0,2])
        with self.assertRaises(ValueError):parse_official_html(html.replace('2026-2','2027-1'),SOURCES[0])
        with self.assertRaises(ValueError):parse_official_html(html.replace('수학 1','수학 2'),SOURCES[0])

    def test_no_silent_unparsed_meeting(self):
        row={'section':'001','professor':'검증용','time_text':'월(09:00~09:50) 미정','room':'24-209'}
        with self.assertRaises(ValueError):source_course(SOURCES[0],row,'test')
        row['time_text']='월(10:00~09:00)'
        with self.assertRaises(ValueError):source_course(SOURCES[0],row,'test')

    def test_snapshot_is_reproducible_from_extract(self):
        source=Path(__file__).with_name('catalog_source_extract.json')
        self.assertEqual(build_catalog(json.loads(source.read_text(encoding='utf-8'))),{k:v for k,v in self.catalog.items() if not k.startswith('_')})

    def test_network_failure_preserves_old_file(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'catalog.json';p.write_text('previous verified catalog')
            with patch('snu_catalog.read_public',side_effect=URLError('connection blocked')):
                with self.assertRaises(URLError):refresh_catalog(p)
            self.assertEqual(p.read_text(),'previous verified catalog')

    def test_robots_denial_preserves_old_file(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'catalog.json';p.write_text('previous')
            with patch('snu_catalog.read_public',return_value='User-agent: *\nDisallow: /'):
                with self.assertRaises(ValueError):refresh_catalog(p)
            self.assertEqual(p.read_text(),'previous')

    def test_error_page_does_not_replace_data(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'catalog.json';p.write_text('previous')
            with patch('snu_catalog.read_public',side_effect=['User-agent: *\nAllow: /','<h1>로그인</h1>']),patch('snu_catalog.time.sleep'):
                with self.assertRaises(ValueError):refresh_catalog(p)
            self.assertEqual(p.read_text(),'previous')


if __name__=='__main__':unittest.main()
