"""건물 식별, 네이버 응답 변환과 도보 출처의 경계 조건. 네트워크 호출은 대역으로 검증."""
from datetime import datetime, timezone, timedelta
from io import BytesIO
import json
import os
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
import unittest

from naver_places import (building_descriptor, building_inventory, coordinates,
                          search_naver, verified_walk_edge, NaverSetupRequired,
                          NaverUnavailable)
from snu_catalog import load_catalog, timetable
from app import calculate
from pathlib import Path


class BuildingTests(unittest.TestCase):
    def test_real_classes_in_one_building_are_grouped(self):
        s=timetable(load_catalog(),['2026-2-F37.204-001','2026-2-F37.204-003'])
        buildings=building_inventory(s)
        self.assertEqual(len(buildings),1)
        self.assertEqual(buildings[0]['id'],'default:26')
        self.assertEqual({r['node_label'] for r in buildings[0]['rooms']},{'26동 102호','26동 101호'})
        self.assertIn('캠퍼스 확인',buildings[0]['label'])
        self.assertEqual(buildings[0]['query'],'서울대학교 26동')

    def test_campus_markers_keep_different_buildings_separate(self):
        a=building_descriptor({'room':'#12-101','node_label':'연건 12동 101호','campus':'연건'})
        b=building_descriptor({'room':'12-101','node_label':'12동 101호','campus':'기본 표기'})
        c=building_descriptor({'room':'*102-102-218','node_label':'평창 102-102동 218호','campus':'평창'})
        self.assertNotEqual(a['id'],b['id'])
        self.assertEqual(a['query'],'서울대학교 연건캠퍼스 12동')
        self.assertEqual(c['building'],'102-102동')
        self.assertIsNone(building_descriptor({'room':'','node_label':''}))
        self.assertIsNone(building_descriptor({'room':'26-101','node_label':'26동 101호','location_known':False}))


class NaverSearchTests(unittest.TestCase):
    @patch.dict(os.environ,{},clear=True)
    def test_missing_key_never_calls_network(self):
        with patch('naver_places.urlopen') as opener:
            with self.assertRaises(NaverSetupRequired):search_naver('서울대학교 26동')
            opener.assert_not_called()

    def test_wgs84_integer_conversion_and_old_tm_rejection(self):
        self.assertEqual(coordinates('1269500000','374600000'),(126.95,37.46))
        self.assertEqual(coordinates(126.95,37.46),(126.95,37.46))
        for pair in [('311277','552097'),('nan',37.46),(126.95,None),(999999999999,99999999999)]:
            with self.assertRaises(ValueError):coordinates(*pair)

    def test_search_request_encoding_response_and_secrets(self):
        # 이 좌표는 API 변환 검증용 합성 값이며, 실제 건물 위치로 배포하지 않는다.
        payload={'items':[{'title':'<b>테스트</b> &amp; 교육동','mapx':'1269500000','mapy':'374600000','roadAddress':'합성 주소'},
                          {'title':'과거 TM 형식','mapx':'311277','mapy':'552097'}]}
        with patch('naver_places.urlopen',return_value=BytesIO(json.dumps(payload).encode())) as opener:
            result=search_naver('서울대학교 26동','test-id','secret-for-test')
        request=opener.call_args.args[0]
        self.assertEqual(urlsplit(request.full_url).netloc,'openapi.naver.com')
        self.assertEqual(parse_qs(urlsplit(request.full_url).query)['query'],['서울대학교 26동'])
        self.assertEqual(request.get_header('X-naver-client-secret'),'secret-for-test')
        self.assertEqual(result['items'][0]['name'],'테스트 & 교육동')
        self.assertEqual(result['items'][0]['lat'],37.46)
        self.assertEqual(result['skipped'],1)
        self.assertNotIn('secret-for-test',json.dumps(result))
        self.assertNotIn('test-id',json.dumps(result))

    def test_remote_failure_has_no_secret_or_fake_candidates(self):
        for failure in [HTTPError('https://openapi.naver.com/',403,'private',{},None),URLError('private'),TimeoutError()]:
            with patch('naver_places.urlopen',side_effect=failure):
                with self.assertRaises(NaverUnavailable) as caught:search_naver('서울대학교','id','secret')
                self.assertNotIn('secret',str(caught.exception))
                self.assertNotIn('private',str(caught.exception))


class WalkingTests(unittest.TestCase):
    def setUp(self):
        self.payload={'from':'강의실 A','to':'활동 장소 B','minutes':8,'distance_m':500,
                      'source_url':'https://naver.me/test-route','checked_on':'2026-11-01',
                      'walking_confirmed':True,'bidirectional':False}

    def test_direction_and_provenance_are_preserved(self):
        edge=verified_walk_edge(self.payload)
        self.assertEqual((edge['minutes'],edge['distance_m']),(8,500))
        self.assertFalse(edge['bidirectional'])
        self.assertEqual(edge['mode'],'walk')
        self.assertEqual(edge['source'],'naver_maps_user_verified')
        self.assertEqual(edge['source_url'],self.payload['source_url'])

    def test_driving_unconfirmed_invalid_and_future_records_are_rejected(self):
        future=(datetime.now(timezone(timedelta(hours=9)))+timedelta(days=2)).date().isoformat()
        for change in [{'walking_confirmed':False},{'minutes':None},{'minutes':0},{'minutes':float('nan')},
                       {'minutes':True},{'source_url':'https://map.naver.com.evil.example/route'},
                       {'source_url':'https://example.com/route'},{'checked_on':future},
                       {'bidirectional':'false'},{'from':'활동 장소 B'}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                verified_walk_edge(dict(self.payload,**change))

    def test_unused_task_weights_can_be_left_unset(self):
        data=json.loads((Path(__file__).parent/'demo.json').read_text())
        task=data['request']['task']
        for key in data['weights']:
            if key!=task:data['weights'][key]={f:0 for f in data['weights'][key]}
        self.assertTrue(calculate(data)['ranked_plans'])
        data['weights'][task]={f:0 for f in data['weights'][task]}
        with self.assertRaises(ValueError):calculate(data)


if __name__=='__main__':unittest.main()
