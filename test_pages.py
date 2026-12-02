"""The Pages worker must agree with Python on actual courses, gaps and rankings."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from app import open_campus_store
from build_pages import build
from snu_catalog import load_catalog, search_courses, timetable

ROOT=Path(__file__).parent


@unittest.skipUnless(shutil.which('node'), 'Node.js is needed to compare the browser engine')
class PagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory=tempfile.TemporaryDirectory()
        cls.site=Path(cls.directory.name)/'site'
        cls.build_result=build(cls.site)
        cls.store=open_campus_store(Path(cls.directory.name)/'observations.sqlite3')
        cls.fixture=json.loads((ROOT/'tests/campus_auto_fixture.json').read_text())

    @classmethod
    def tearDownClass(cls):cls.directory.cleanup()

    def run_requests(self,requests):
        result=subprocess.run(['node',str(ROOT/'tests/pages_runner.cjs'),str(self.site)],
                              input=json.dumps(requests),text=True,capture_output=True,check=True,timeout=30)
        return json.loads(result.stdout)

    def test_site_has_relative_assets_and_no_personal_database(self):
        self.assertEqual(self.build_result['courses'],8654)
        self.assertEqual(self.build_result['candidates'],156)
        html=(self.site/'index.html').read_text()
        self.assertIn('src="./pages-client.js?v=',html)
        self.assertNotIn('src="/',html)
        self.assertNotIn('href="/advanced"',html)
        self.assertFalse(any('.sqlite' in p.name for p in self.site.rglob('*')))
        self.assertFalse(any(p.name.startswith('.env') for p in self.site.rglob('*')))
        self.assertIn('ODbL',(self.site/'SOURCES.md').read_text())

    def test_unrelated_output_files_cannot_enter_the_public_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            private=Path(directory)/'personal.sqlite3';private.write_bytes(b'private observations')
            with self.assertRaises(ValueError):build(directory)
            self.assertEqual(private.read_bytes(),b'private observations')

    def test_search_and_real_timetable_match_python(self):
        catalog=load_catalog()
        requests=[{'url':'/api/catalog?q=F31.110&status=설강&limit=8'},
                  {'url':'/api/timetable','data':{'course_ids':self.fixture['course_ids']}}]
        search,schedule=self.run_requests(requests)
        expected=search_courses(catalog,'F31.110',status='설강',limit=8)
        self.assertEqual(search['matched'],expected['matched'])
        self.assertEqual([c['id'] for c in search['courses']],[c['id'] for c in expected['courses']])
        expected=timetable(catalog,self.fixture['course_ids'])
        for key in ('meetings','gaps','pending','conflicts','gap_threshold_minutes'):
            self.assertEqual(schedule[key],expected[key],key)

    def test_manual_times_cutoff_pending_and_overlaps_match_python(self):
        catalog=load_catalog();ids=self.fixture['course_ids'][:2]
        payloads=[]
        for gap in (20,21):
            payloads.append({'course_ids':ids,'overrides':{
                ids[0]:{'mode':'custom','meetings':[{'weekday':0,'start':'09:00','end':'10:00','room':'5-101-1'}]},
                ids[1]:{'mode':'custom','meetings':[{'weekday':0,'start':f'10:{gap:02d}','end':'12:00','room':'24-207'}]}}})
        pending=next(c for c in catalog['courses'] if c['session_options'])
        payloads.append({'course_ids':[pending['id']]})
        payloads.append({'course_ids':[pending['id']],'session_choices':{pending['id']:pending['session_options'][0]}})
        payloads.append({'course_ids':ids,'overrides':{id:{'mode':'custom','meetings':[{'weekday':6,'start':'08:00','end':'09:00','room':'#26-102'}]} for id in ids}})
        results=self.run_requests([{'url':'/api/timetable','data':p} for p in payloads])
        for payload,result in zip(payloads,results):
            expected=timetable(catalog,**payload)
            for key in ('meetings','gaps','pending','conflicts'):
                self.assertEqual(result[key],expected[key],key)

    def test_actual_recommendation_scores_times_and_personal_ranks_match_python(self):
        schedule=timetable(load_catalog(),self.fixture['course_ids'])
        candidates=self.store.overview()['candidates'];by_name={p['name']:p['id'] for p in candidates}
        central,gwanjeong=by_name['중앙도서관'],by_name['관정도서관']
        requests=[]
        for index,gap in enumerate(schedule['gaps']):
            query={'mode':'automatic','start':gap['previous']['node_label'],'end':gap['next']['node_label'],
                   'start_meeting':gap['previous'],'end_meeting':gap['next'],'weekday':gap['weekday'],
                   'start_time':gap['start_time'],'end_time':gap['end_time'],'buffer':5,'min_activity':20,
                   'task':['study','rest','laptop','study'][index],'limit':3}
            if index<2:
                query.update(place_ids=[central,gwanjeong],
                             place_ratings={central:{'quiet':0,'facility':1},gwanjeong:{'quiet':1,'facility':0}},
                             ranking_weights={'quiet':5 if index==0 else 0,'facility':0 if index==0 else 5,'uncrowded':0,'preference':0,'travel':0})
            requests.append({'url':'/api/campus/recommend','data':query})
        before=self.store.export_snapshot()
        results=self.run_requests(requests)
        for request,result in zip(requests,results):
            expected=self.store.recommend_gap(request['data'])
            self.assertNotIn('error',result)
            self.assertEqual([p['place_id'] for p in result['ranked_plans']],[p['place_id'] for p in expected['ranked_plans']])
            for actual,reference in zip(result['ranked_plans'],expected['ranked_plans']):
                for key in ('score','quality','activity_minutes','travel_minutes','inbound_minutes','outbound_minutes','arrival_next'):
                    self.assertAlmostEqual(actual[key],reference[key],places=7,msg=key)
                self.assertTrue(actual['path_coordinates']['inbound'])
                self.assertTrue(actual['route_sources'])
        self.assertEqual(before,self.store.export_snapshot())

    def test_personal_events_and_detailed_purposes_match_python(self):
        from campus_purposes import PURPOSES
        event={'id':'lunch','title':'점심','weekdays':[0,2],'start':'11:20','end':'11:40','kind':'lunch','room':'','place_id':''}
        payload={'course_ids':self.fixture['course_ids'],'personal_events':[event]}
        result=self.run_requests([{'url':'/api/timetable','data':payload}])[0]
        expected=timetable(load_catalog(),**payload)
        for key in ('personal_events','meetings','gaps','conflicts','pending'):
            self.assertEqual(result[key],expected[key],key)
        query={'mode':'automatic','start':'26동 102호','end':'28동 101호','weekday':0,'start_time':'12:00','end_time':'14:00','limit':3}
        requests=[{'url':'/api/campus/recommend','data':dict(query,task=task)} for task in PURPOSES]
        for request,result in zip(requests,self.run_requests(requests)):
            expected=self.store.recommend_gap(request['data'])
            self.assertNotIn('error',result)
            self.assertEqual(result['request']['task'],request['data']['task'])
            self.assertTrue(result['ranked_plans'])
            self.assertEqual([p['place_id'] for p in result['ranked_plans']],[p['place_id'] for p in expected['ranked_plans']])
            for actual,reference in zip(result['ranked_plans'],expected['ranked_plans']):
                self.assertAlmostEqual(actual['score'],reference['score'],places=7)

    def test_map_retains_source_geometries(self):
        from campus import campus_map
        result=self.run_requests([{'url':'/api/campus/map'}])[0]
        self.assertEqual(result,campus_map(self.store.overview()))
        self.assertEqual(len(result['buildings']),259)
        self.assertEqual(len(result['paths']),997)
        self.assertEqual(len(result['places']),284)

    def test_user_split_times_and_complete_itinerary_match_python(self):
        candidates=self.store.overview()['candidates']
        ids=[p['id'] for p in candidates if p['name'] in ('중앙도서관','관정도서관')]
        q={'mode':'automatic','start':'25동 101호','end':'24동 207호','weekday':0,
           'start_time':'10:50','end_time':'12:30','task':'study','min_activity':5,'buffer':5,
           'place_ids':ids,'ranking_weights':{'quiet':3,'uncrowded':2,'facility':3,'preference':2,'travel':2},
           'segments':[{'end_time':'11:10','task':'meal'},{'end_time':'11:40','task':'reading'},{'end_time':'12:30','task':'group'}]}
        payloads=[q,dict(q,segments=[{'minutes':20,'task':'meal'},{'minutes':30,'task':'reading'},{'minutes':50,'task':'group'}]),dict(q,ranking_weights=dict.fromkeys(q['ranking_weights'],1)),
                  dict(q,segments=[{'end_time':'10:51','task':'meal'},{'end_time':'12:30','task':'study'}])]
        results=self.run_requests([{'url':'/api/campus/recommend','data':p} for p in payloads])
        for payload,result in zip(payloads,results):
            expected=self.store.recommend_gap(payload)
            self.assertNotIn('error',result)
            self.assertEqual(len(result['ranked_plans']),len(expected['ranked_plans']))
            self.assertEqual(result.get('failed_segment'),expected.get('failed_segment'))
            if not result['ranked_plans']:continue
            actual,reference=result['ranked_plans'][0],expected['ranked_plans'][0]
            for key in ('score','travel_minutes','activity_minutes','arrival_next'):
                self.assertAlmostEqual(actual[key],reference[key],places=7)
            self.assertEqual([s['place_id'] for s in actual['segments']],[s['place_id'] for s in reference['segments']])
            for a,b in zip(actual['segments'],reference['segments']):
                for key in ('start_time','end_time','task'):self.assertEqual(a[key],b[key])
                for key in ('activity_start','activity_end','inbound_minutes','outbound_minutes'):
                    self.assertAlmostEqual(a[key],b[key],places=7)
            self.assertTrue(actual['path_coordinates']['inbound'])
            self.assertTrue(actual['path_coordinates']['outbound'])
        for segments in ([],None,[{'minutes':20,'task':'study'},{'minutes':79,'task':'rest'}],[{'minutes':True,'task':'study'},{'minutes':99,'task':'rest'}],[{'minutes':0,'task':'study'},{'minutes':100,'task':'rest'}],[{'end_time':'11:40','task':'study'},{'end_time':'12:30','task':'unknown'}],
                         [{'end_time':'10:50','task':'study'},{'end_time':'12:30','task':'rest'}]):
            self.assertIn('error',self.run_requests([{'url':'/api/campus/recommend','data':dict(q,segments=segments)}])[0])

    def test_invalid_settings_and_other_campuses_do_not_produce_plans(self):
        base={'mode':'automatic','start':'26동 102호','end':'28동 101호','weekday':0,'start_time':'12:00','end_time':'13:00','task':'study'}
        changes=[{'start':'연건 26동 102호'},
                 {'end_time':'12:20','min_activity':1,'buffer':0},
                 {'ranking_weights':dict.fromkeys(['quiet','uncrowded','facility','preference','travel'],0)},
                 {'place_ratings':{'missing':{'quiet':.5}}}]
        results=self.run_requests([{'url':'/api/campus/recommend','data':dict(base,**change)} for change in changes])
        self.assertFalse(results[0]['ranked_plans']);self.assertTrue(results[0]['missing_bindings'])
        self.assertFalse(results[1]['ranked_plans']);self.assertTrue(results[1]['gap_not_eligible'])
        self.assertIn('error',results[2]);self.assertIn('error',results[3])


if __name__=='__main__':unittest.main()
