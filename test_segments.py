"""Global combinations, directed transfers and user-specified interval limits."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from campus import CampusStore
from test_campus_auto import point


class SegmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=CampusStore(Path(self.tmp.name)/'segments.sqlite3')
        self.store.import_bundle({'places':[
            point('a','26동','classroom',37.46,'26'),point('b','28동','classroom',37.461,'28'),
            point('x','학습실','study_space',37.4603,facility={'study':1,'laptop':1,'rest':0}),
            point('y','휴게실','student_space',37.4604,facility={'study':.8,'laptop':.8,'rest':1})],
            'edges':[],'metadata':{}})
        self.graph={'nodes':[{'id':x} for x in ['a','b','x','y']],
                    'edges':[{'from':a,'to':b,'minutes':m,'bidirectional':False,'kind':'verified'} for a,b,m in [('a','x',1),('a','y',4),('x','y',30),('y','x',30),('x','b',30),('y','b',1)]],
                    'metadata':{}}
        self.q={'mode':'automatic','start':'26동 102호','end':'28동 101호','weekday':0,'start_time':'12:00','end_time':'12:30','task':'study','buffer':0,'min_activity':5,'classroom_indoor_minutes':0,
                'place_ids':['x','y'],'ranking_weights':{'quiet':0,'uncrowded':0,'facility':1,'preference':0,'travel':0},
                'segments':[{'end_time':'12:10','task':'study'},{'end_time':'12:30','task':'rest'}]}

    def recommend(self,q=None):
        with patch('campus_routing.build_graph',return_value=self.graph):return self.store.recommend_gap(q or self.q)

    def test_history_is_applied_per_segment_purpose(self):
        q = dict(self.q, ranking_weights=dict(quiet=0,uncrowded=0,facility=0,preference=1,travel=0),
                 task_place_ratings={'study': {'x': {'preference': .9}, 'y': {'preference': .8}},
                                     'rest': {'x': {'preference': .1}, 'y': {'preference': .2}}})
        result = self.recommend(q)
        steps = result['ranked_plans'][0]['segments']
        for step in steps:
            self.assertEqual(step['ranking_components']['preference'],
                             q['task_place_ratings'][step['task']][step['place_id']]['preference'])

    def test_global_choice_avoids_a_greedy_dead_end_and_stays_in_one_place(self):
        before=self.store.export_snapshot();result=self.recommend();p=result['ranked_plans'][0]
        self.assertEqual([s['place_id'] for s in p['segments']],['y','y'])
        self.assertEqual([s['inbound_minutes'] for s in p['segments']],[4,0])
        self.assertEqual(p['travel_minutes'],5)
        self.assertAlmostEqual(p['score'],(80*10+100*20)/30)
        self.assertEqual(p['activity_minutes']+p['travel_minutes'],30)
        self.assertEqual(before,self.store.export_snapshot())

    def test_transfer_comes_from_previous_place_and_buffer_only_applies_last(self):
        self.graph['edges'][2]['minutes']=3
        q=dict(self.q,buffer=2);result=self.recommend(q);p=result['ranked_plans'][0]
        self.assertEqual([s['place_id'] for s in p['segments']],['x','y'])
        first,last=p['segments']
        self.assertEqual(first['activity_end'],730)
        self.assertEqual(last['inbound_minutes'],3)
        self.assertEqual(last['activity_start'],733)
        self.assertEqual(last['activity_end'],747)
        self.assertEqual(p['arrival_next'],748)
        self.assertEqual(p['activity_minutes']+p['travel_minutes']+2,30)

    def test_twenty_minute_or_shorter_subintervals_are_allowed(self):
        self.assertTrue(self.recommend()['ranked_plans'])
        q=dict(self.q,end_time='12:20',segments=[{'end_time':'12:10','task':'study'},{'end_time':'12:20','task':'rest'}])
        self.assertTrue(self.recommend(q)['gap_not_eligible'])

    def test_infeasible_intervals_never_return_a_partial_plan(self):
        q=dict(self.q,segments=[{'end_time':'12:01','task':'study'},{'end_time':'12:30','task':'rest'}])
        r=self.recommend(q)
        self.assertFalse(r['ranked_plans']);self.assertEqual(r['failed_segment'],0)
        self.assertIn('최소',r['segment_issue'])

    def test_duration_inputs_match_legacy_boundaries(self):
        old=self.recommend()['ranked_plans'][0]
        q=dict(self.q,segments=[{'minutes':10,'task':'study'},{'minutes':20,'task':'rest'}])
        new=self.recommend(q)['ranked_plans'][0]
        self.assertEqual(old,new)
        self.assertEqual([s['minutes'] for s in new['segments']],[10,20])

    def test_invalid_duration_totals_and_values_are_rejected(self):
        for minutes in ([0,30],[-1,31],[True,29],[1.5,28.5],[10,19],[10,21],[10,'20'],[10,None]):
            with self.subTest(minutes=minutes),self.assertRaises(ValueError):
                self.recommend(dict(self.q,segments=[{'minutes':m,'task':'study'} for m in minutes]))
        for segments in ([{'minutes':10,'task':'study'},{'end_time':'12:30','task':'rest'}],
                         [{'minutes':10,'end_time':'12:10','task':'study'},{'minutes':20,'task':'rest'}]):
            with self.assertRaises(ValueError):self.recommend(dict(self.q,segments=segments))

    def test_invalid_boundaries_purposes_and_counts_are_rejected(self):
        for raw in ([],None,[{'end_time':'12:30','task':'study'}],
                    [{'end_time':'12:00','task':'study'},{'end_time':'12:30','task':'rest'}],
                    [{'end_time':'12:20','task':'study'},{'end_time':'12:10','task':'rest'}],
                    [{'end_time':'12:10','task':'bad'},{'end_time':'12:30','task':'rest'}],
                    [{'end_time':'12:10','task':'study'},{'end_time':'12:29','task':'rest'}],
                    [{'end_time':'25:00','task':'study'}]*9):
            with self.subTest(raw=raw),self.assertRaises(ValueError):self.recommend(dict(self.q,segments=raw))


if __name__=='__main__':unittest.main()
