"""Automatic recommendation tests use explicitly synthetic geometry and policy scores."""
import copy
import tempfile
from pathlib import Path
import unittest

from campus import CampusStore
from campus_auto import resolve_classroom


def point(ident, name, category, lat, building_number=None, **extra):
    p={'id':ident,'name':name,'category':category,'lat':lat,'lng':126.95,
       'source_url':'https://example.org/synthetic-test-map','checked_on':'2026-11-01',
       'accessible':None,'hours':None,'quiet':None,'uncrowded':None,'preference':None,
       'facility':{'study':None,'laptop':None,'rest':None},'source_note':''}
    if building_number:p['building_number']=building_number
    p.update(extra)
    return p


class AutomaticCampusTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=CampusStore(Path(self.tmp.name)/'auto.db')
        self.store.import_bundle({'places':[
            point('a','26동','classroom',37.46,'26'),
            point('b','28동','classroom',37.4615,'28'),
            point('library','합성 도서관','library',37.4605,purposes=['study','laptop']),
            point('fallback','합성 강의동','study_building',37.4601,purposes=['study','laptop']),
            point('field','합성 운동장','sports',37.4606,purposes=['rest'])],
            'edges':[], 'metadata':{'reference_paths':[{'id':'synthetic-path','kind':'footway',
                'source_url':'https://example.org/synthetic-path','geometry':[[37.46,126.95],[37.4605,126.95],[37.4615,126.95]]}]}})
        self.query={'mode':'automatic','start':'26동 102호','end':'28동 101호','weekday':0,
                    'start_time':'12:00','end_time':'13:00','task':'study','buffer':5,'min_activity':20}

    def test_purpose_history_and_explicit_preference_priority(self):
        query = dict(self.query, place_ids=['library', 'fallback'],
                     ranking_weights=dict(quiet=0, uncrowded=0, facility=0, preference=1, travel=0),
                     task_place_ratings={'study': {'library': {'preference': 0}, 'fallback': {'preference': 1}}})
        before = self.store.export_snapshot()
        self.assertEqual(self.store.recommend_gap(query)['ranked_plans'][0]['place_id'], 'fallback')
        query['place_ratings'] = {'library': {'preference': 1}, 'fallback': {'preference': 0}}
        self.assertEqual(self.store.recommend_gap(query)['ranked_plans'][0]['place_id'], 'library')
        self.assertEqual(before, self.store.export_snapshot())
        del query['place_ratings']
        query['task'] = 'laptop'
        result = self.store.recommend_gap(query)
        self.assertNotEqual(result['ranked_plans'][0]['components']['preference'], 0)
        query['task_place_ratings']['study']['library']['preference'] = 2
        with self.assertRaises(ValueError):
            self.store.recommend_gap(query)

    def tearDown(self):self.tmp.cleanup()

    def test_empty_observations_auto_ranks_and_does_not_persist_model(self):
        before=self.store.export_snapshot()
        result=self.store.recommend_gap(self.query)
        self.assertEqual(result['missing_bindings'],[])
        self.assertEqual(result['ranked_plans'][0]['place_id'],'library')
        self.assertEqual(result['resolution']['start']['building_number'],'26')
        self.assertEqual(result['ranked_plan_count'],2)
        p=result['ranked_plans'][0]
        self.assertTrue(p['suitability_estimated'])
        self.assertTrue(p['estimated'])
        self.assertEqual(set(p['modeled_score_fields']),{'quiet','uncrowded','facility','preference'})
        self.assertAlmostEqual(p['activity_minutes']+p['travel_minutes']+5,60)
        self.assertLessEqual(p['arrival_next'],775)
        self.assertEqual(p['indoor_minutes'],4)
        self.assertTrue(p['path_coordinates']['inbound'])
        self.assertTrue(any(r['place_id']=='field' for r in result['rejected']))
        self.assertEqual(self.store.export_snapshot(),before)
        self.assertEqual(self.store.overview()['edges'],[])
        self.assertFalse(self.store.recommend_gap(dict(self.query,mode='manual'))['ranked_plans'])

    def test_user_scores_override_defaults_without_ignoring_zero(self):
        p=next(p for p in self.store.overview()['places'] if p['id']=='library')
        p.update(quiet=0,uncrowded=.2,preference=.3,facility={'study':.4,'laptop':None,'rest':None})
        self.store.save_place(p)
        result=self.store.recommend_gap(dict(self.query,place_ids=['library']))
        plan=result['ranked_plans'][0]
        self.assertEqual(plan['components'],{'quiet':0,'uncrowded':.2,'preference':.3,'facility':.4})
        self.assertEqual(plan['modeled_score_fields'],[])
        self.assertFalse(plan['suitability_estimated'])

    def test_named_room_uses_parent_and_disclosed_indoor_model_no_room_coordinates(self):
        self.store.apply_candidate_catalog({'records':[{
            'id':'named:room','name':'합성 열람실','category':'study_space','candidate':True,
            'candidate_reason':'합성 문서','location_known':False,'scope':'named_space',
            'parent_place_id':'library','purposes':['study']} ]})
        before=self.store.export_snapshot()
        result=self.store.recommend_gap(dict(self.query,place_ids=['named:room']))
        plan=result['ranked_plans'][0]
        self.assertEqual(plan['place_id'],'named:room')
        self.assertEqual(plan['anchor_place_id'],'library')
        self.assertEqual(plan['indoor_minutes'],8)
        self.assertIn('호실 좌표를 생성하지',plan['location_note'])
        self.assertNotIn('lat',next(p for p in self.store.candidate_catalog()['records'] if p['id']=='named:room'))
        self.assertEqual(before,self.store.export_snapshot())

    def test_other_campuses_ambiguous_and_empty_classrooms_are_not_guessed(self):
        for room in ['연건 26동 102호','평창 26동 102호','시흥 26동 102호','#26-102','*26-102','26동102호/28동101호','']:
            with self.subTest(room=room):
                result=self.store.recommend_gap(dict(self.query,start=room))
                self.assertTrue(result['missing_bindings'])
                self.assertFalse(result['ranked_plans'])
        self.store.save_place(point('duplicate26','중복26동','classroom',37.46,'26'))
        self.assertFalse(resolve_classroom('26동 102호',self.store.overview())['resolved'])
        self.store.save_binding({'room':'26동 102호','place_id':'a','indoor_minutes':3})
        resolved=resolve_classroom('26동 102호',self.store.overview())
        self.assertTrue(resolved['resolved'])
        self.assertEqual(resolved['source'],'user_binding')
        self.assertEqual(resolved['indoor_minutes'],3)

    def test_located_department_room_does_not_duplicate_parent_building_match(self):
        self.store.save_place(point('building301','301동','study_building',37.46,'301',scope='building'))
        self.store.save_place(point('named:department','합성 과방','department_room',37.4601,'301',
                                    scope='named_space',parent_place_id='building301',room='314호',department='합성학과'))
        state=self.store.overview()
        resolved=resolve_classroom('301동 104호',state)
        self.assertTrue(resolved['resolved'])
        self.assertEqual(resolved['place_id'],'building301')
        direct=resolve_classroom('named:department',state)
        self.assertEqual(direct['place_id'],'named:department')
        self.store.save_binding({'room':'301동 314호','place_id':'named:department','indoor_minutes':1})
        manual=resolve_classroom('301동 314호',self.store.overview())
        self.assertEqual(manual['place_id'],'named:department')
        self.assertEqual(manual['source'],'user_binding')
        self.store.save_place(point('duplicate301','다른 301동','classroom',37.461,'301',scope='building'))
        self.assertFalse(resolve_classroom('301동 104호',self.store.overview())['resolved'])

    def test_raw_room_recovers_catalog_label_only_with_known_number(self):
        self.store.save_place(point('building5','5동','classroom',37.46,'5'))
        state=self.store.overview()
        raw={'room':'5-101-1','raw_room':'5-101-1(무선랜제공)','campus':'기본 표기','location_known':True}
        self.assertEqual(resolve_classroom('5-101동 1호',state,meeting=raw)['place_id'],'building5')
        self.assertFalse(resolve_classroom('5-101동 1호',state)['resolved'])
        self.assertEqual(resolve_classroom('(관악)26-102',state)['place_id'],'a')
        self.assertFalse(resolve_classroom('26동 102호',state,meeting={'room':'26-102','campus':'연건'})['resolved'])

    def test_short_gap_deadline_and_result_limit(self):
        result=self.store.recommend_gap(dict(self.query,end_time='12:10'))
        self.assertFalse(result['ranked_plans'])
        result=self.store.recommend_gap(dict(self.query,limit=1))
        self.assertEqual(len(result['ranked_plans']),1)
        self.assertEqual(result['ranked_plan_count'],2)
        for changes in [{'limit':0},{'speed_m_per_min':float('nan')},{'classroom_indoor_minutes':-1}, {'weights':[]}, {'weights':{}}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.store.recommend_gap(dict(self.query,**changes))

    def test_twenty_minute_interval_is_not_recommended_even_with_one_minute_activity(self):
        for end in ('12:01','12:10','12:20'):
            result=self.store.recommend_gap(dict(self.query,end_time=end,buffer=0,min_activity=1))
            self.assertFalse(result['ranked_plans'])
            self.assertTrue(result['gap_not_eligible'])
        result=self.store.recommend_gap(dict(self.query,end_time='12:21',buffer=0,min_activity=1))
        self.assertTrue(result['ranked_plans'])

    def test_personal_ratings_and_importance_reverse_ranking_before_limit(self):
        near = point('near', '직접 고른 가까운 건물', 'library', 37.4605)
        far = point('far', '직접 고른 집중 건물', 'library', 37.4605)
        far['lng'] = 126.9507
        self.store.save_place(near);self.store.save_place(far)
        before = self.store.export_snapshot()
        ratings = {'near': {'quiet': 0, 'facility': 1}, 'far': {'quiet': 1, 'facility': 0}}
        query = dict(self.query, place_ids=['near','far'], place_ratings=ratings, limit=1)
        weights = {'quiet': 5, 'uncrowded': 0, 'facility': 0, 'preference': 0, 'travel': 0}
        focused = self.store.recommend_gap(dict(query, ranking_weights=weights))
        self.assertEqual(focused['ranked_plans'][0]['place_id'], 'far')
        self.assertEqual(focused['ranked_plans'][0]['score'], 100)
        self.assertEqual(focused['ranked_plan_count'], 2)
        facility = dict(weights, quiet=0, facility=5)
        equipped = self.store.recommend_gap(dict(query, ranking_weights=facility))
        self.assertEqual(equipped['ranked_plans'][0]['place_id'], 'near')
        distance = dict(weights, quiet=0, travel=5)
        closest = self.store.recommend_gap(dict(query, ranking_weights=distance))
        self.assertEqual(closest['ranked_plans'][0]['place_id'], 'near')
        self.assertGreater(focused['ranked_plans'][0]['travel_minutes'], closest['ranked_plans'][0]['travel_minutes'])
        self.assertEqual(before, self.store.export_snapshot())

    def test_user_selected_buildings_are_eligible_for_their_chosen_purpose(self):
        weights = {'quiet': 1, 'uncrowded': 1, 'facility': 1, 'preference': 1, 'travel': 1}
        query = dict(self.query,task='rest',place_ids=['library'],ranking_weights=weights)
        result = self.store.recommend_gap(query)
        self.assertEqual([p['place_id'] for p in result['ranked_plans']], ['library'])
        # The legacy purpose policy is retained for requests without personal weights.
        del query['ranking_weights']
        self.assertFalse(self.store.recommend_gap(query)['ranked_plans'])

    def test_personal_input_validation_is_strict(self):
        valid = {'quiet': 1, 'uncrowded': 1, 'facility': 1, 'preference': 1, 'travel': 1}
        invalid = [
            {'place_ratings': []}, {'place_ratings': {'missing': {'quiet': .5}}},
            {'place_ratings': {'library': {'quiet': -1}}},
            {'place_ratings': {'library': {'quiet': float('nan')}}},
            {'place_ratings': {'library': {'quiet': True}}},
            {'place_ratings': {'library': {'made_up': .5}}},
            {'ranking_weights': {}}, {'ranking_weights': []},
            {'ranking_weights': dict.fromkeys(valid, 0)},
            {'ranking_weights': dict(valid, travel=-1)},
        ]
        for changes in invalid:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.store.recommend_gap(dict(self.query, **changes))


if __name__=='__main__':unittest.main()
