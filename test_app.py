"""웹 화면을 연결하는 Python API와 시간 표시의 통합 검증. 외부 패키지 불필요."""
import copy
from html.parser import HTMLParser
import http.client
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
import unittest
from app import Handler, calculate
from planner import clock

ROOT=Path(__file__).parent
DEMO=json.loads((ROOT/'demo.json').read_text(encoding='utf-8'))


class DisplayDataTests(unittest.TestCase):
    def test_every_scenario_has_complete_timeline(self):
        scenarios=json.loads((ROOT/'scenarios.json').read_text(encoding='utf-8'))
        for scenario in scenarios:
            result=calculate(scenario['data'])
            for plan in result['ranked_plans']:
                cursor=clock(result['request']['start_time'])
                for segment in plan['timeline']:
                    self.assertAlmostEqual(cursor,segment['start'])
                    self.assertGreater(segment['minutes'],0)
                    cursor=segment['end']
                self.assertAlmostEqual(cursor,clock(result['request']['end_time']))
                self.assertAlmostEqual(sum(s['minutes'] for s in plan['timeline'] if s['kind']=='activity'),plan['activity_minutes'])

    def test_meal_is_shown_in_timeline(self):
        data=copy.deepcopy(DEMO);data['request']['meal_required']=True
        r=calculate(data)['ranked_plans'][0]
        self.assertEqual(sum(s['minutes'] for s in r['timeline'] if s['kind']=='meal'),30)
        self.assertAlmostEqual(sum(s['minutes'] for s in r['timeline'] if s['kind']=='walk'),r['walk_minutes'])

    def test_early_close_includes_wait_at_classroom(self):
        data=copy.deepcopy(DEMO);data['places'][0]['hours']={'0':[['12:30','13:00']]}
        r=next(p for p in calculate(data)['ranked_plans'] if p['place']=='도서관_가상')
        self.assertEqual(sum(s['minutes'] for s in r['timeline'] if s['kind']=='wait'),36)

    def test_no_meal_allows_unused_empty_duration(self):
        data=copy.deepcopy(DEMO);data['request']['meal_minutes']=None
        self.assertTrue(calculate(data)['ranked_plans'])
        data['request']['meal_required']=True
        with self.assertRaises(ValueError):calculate(data)

    def test_baseline_and_ranking_match(self):
        r=calculate(DEMO)
        self.assertEqual(r['baselines']['proposed']['place'],r['ranked_plans'][0]['place'])
        self.assertAlmostEqual(r['ranked_plans'][0]['score'],61.38)

    def test_static_ids_and_script_bindings(self):
        class IDs(HTMLParser):
            def __init__(self):super().__init__();self.ids=[];self.assets=[]
            def handle_starttag(self,tag,attrs):
                values=dict(attrs)
                if 'id' in values:self.ids.append(values['id'])
                if tag=='script' and 'src' in values:self.assets.append(values['src'])
        parser=IDs();parser.feed((ROOT/'web/advanced.html').read_text())
        self.assertEqual(len(parser.ids),len(set(parser.ids)))
        script=(ROOT/'web/app.js').read_text()
        literal_ids=set(re.findall(r"\$\('([^']+)'\)",script))
        self.assertFalse(literal_ids-set(parser.ids))
        self.assertEqual(parser.assets,['/app.js','/campus.js'])


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def request(self,path,body=None,origin=None):
        connection=http.client.HTTPConnection(*self.server.server_address,timeout=5)
        headers={'Content-Type':'application/json'}
        if origin:headers['Origin']=origin
        connection.request('POST' if body is not None else 'GET',path,body,headers)
        response=connection.getresponse();status=response.status;raw=response.read();connection.close()
        return status,raw
    def test_static_routes(self):
        for path in ('/','/settings','/settings/','/advanced','/simple.css','/simple.js','/style.css','/app.js','/api/demo'):
            status,body=self.request(path)
            self.assertEqual(status,200);self.assertTrue(body)
    def test_actual_catalog_search(self):
        status,body=self.request('/api/catalog?q=F31.110')
        self.assertEqual(status,200)
        result=json.loads(body)
        self.assertEqual(result['total'],8654)
        self.assertEqual(result['matched'],11)
        self.assertEqual({c['code'] for c in result['courses'][:3]},{'F31.110'})
        self.assertFalse(any(k.startswith('_') for k in result))
        self.assertFalse(result['live_sugang_verified'])
    def test_paginated_xls_and_selected_lookup(self):
        status,body=self.request('/api/catalog?status='+__import__('urllib.parse',fromlist=['quote']).quote('설강')+'&page=2&limit=30')
        self.assertEqual(status,200)
        result=json.loads(body)
        self.assertEqual((result['total'],result['matched'],result['page'],len(result['courses'])),(8654,7760,2,30))
        status,body=self.request('/api/catalog/selected?ids=2026-2-F37.204-002')
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)['courses'][0]['professor'],'우현제')
        self.assertEqual(self.request('/api/catalog?page=0')[0],400)

    def test_timetable_api(self):
        status,body=self.request('/api/timetable',json.dumps({'course_ids':['2026-2-F31.105-001','2026-2-F31.110-002']}).encode())
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)['gaps'][0]['minutes'],100)
        self.assertEqual({b['building'] for b in json.loads(body)['buildings']},{'25동','24동'})
        self.assertEqual(self.request('/api/timetable',b'{"course_ids":["unknown"]}')[0],400)
    def test_map_api_requires_setup_and_keeps_walking_provenance(self):
        from unittest.mock import patch
        status,body=self.request('/api/maps/status')
        self.assertEqual(status,200)
        self.assertFalse(json.loads(body)['walking_api'])
        with patch.dict('os.environ',{},clear=True):
            status,body=self.request('/api/maps/search',json.dumps({'query':'서울대학교 26동'}).encode())
        self.assertEqual(status,428)
        self.assertTrue(json.loads(body)['needs_credentials'])
        route={'from':'A','to':'B','minutes':7,'source_url':'https://naver.me/example',
               'checked_on':'2026-11-01','walking_confirmed':True}
        status,body=self.request('/api/maps/walk',json.dumps(route).encode())
        self.assertEqual(status,200)
        edge=json.loads(body)['edge']
        self.assertEqual(edge['mode'],'walk')
        self.assertFalse(edge['bidirectional'])
        route['walking_confirmed']=False
        self.assertEqual(self.request('/api/maps/walk',json.dumps(route).encode())[0],400)
        self.assertEqual(self.request('/api/maps/search',b'{}','https://example.com')[0],403)
    def test_no_arbitrary_file_access(self):
        self.assertEqual(self.request('/../planner.py')[0],404)
        self.assertEqual(self.request('/planner.py')[0],404)
    def test_valid_recommendation(self):
        status,body=self.request('/api/recommend',json.dumps(DEMO).encode())
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)['ranked_plans'][0]['place'],'도서관_가상')
    def test_invalid_json(self):
        self.assertEqual(self.request('/api/recommend',b'{')[0],400)
        self.assertEqual(self.request('/api/recommend',b'[]')[0],400)
    def test_incomplete_input(self):
        data=copy.deepcopy(DEMO);data['edges'][0]['minutes']=None
        self.assertEqual(self.request('/api/recommend',json.dumps(data).encode())[0],400)
    def test_cross_origin(self):
        self.assertEqual(self.request('/api/recommend',b'{}','https://example.com')[0],403)
    def test_body_size(self):
        connection=http.client.HTTPConnection(*self.server.server_address,timeout=5)
        try:
            connection.putrequest('POST','/api/recommend')
            connection.putheader('Content-Length',str(2*1024*1024+1))
            connection.endheaders()
            response=connection.getresponse()
            self.assertEqual(response.status,413)
            response.read()
        finally:
            connection.close()


if __name__=='__main__':unittest.main()
