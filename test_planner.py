"""표준 unittest 검증. 실행: python -m unittest discover -s . -v"""
import copy
import json
import math
from pathlib import Path
import random
import unittest
from unittest.mock import patch
from planner import dijkstra, recommend, validate, slot, wizard, clock, graph_of

BASE = json.loads(Path(__file__).with_name('demo.json').read_text(encoding='utf-8'))


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.data = copy.deepcopy(BASE)

    def test_demo_expected(self):
        row = recommend(self.data)['ranked_plans'][0]
        self.assertEqual(row['place'], '도서관_가상')
        self.assertEqual(row['activity_minutes'], 66)
        self.assertAlmostEqual(row['score'], 61.38)

    def test_dijkstra_against_floyd_random_directed(self):
        rng = random.Random(20261123)
        for _ in range(30):
            nodes = list('ABCDEF')
            g = {n: [] for n in nodes}
            d = {(a,b): 0 if a == b else math.inf for a in nodes for b in nodes}
            for a in nodes:
                for b in nodes:
                    if a != b and rng.random() < .35:
                        w = rng.randrange(0, 20)
                        g[a].append((b,w));d[a,b]=w
            for k in nodes:
                for i in nodes:
                    for j in nodes:
                        d[i,j]=min(d[i,j], d[i,k]+d[k,j])
            for a in nodes:
                got,_=dijkstra(g,a)
                self.assertEqual(got, {b:d[a,b] for b in nodes})

    def test_meal_precedes_activity_and_deadline(self):
        self.data['request']['meal_required']=True
        result=recommend(self.data)
        self.assertTrue(result['ranked_plans'])
        for r in result['ranked_plans']:
            self.assertLessEqual(r['meal']['end'],r['activity_start'])
            self.assertEqual(r['meal']['end']-r['meal']['start'],30)
            self.assertLessEqual(r['arrival_next'],805)

    def test_closed_all(self):
        self.data['request']['weekday']=6
        self.assertFalse(recommend(self.data)['ranked_plans'])

    def test_disconnected(self):
        self.data['edges']=[]
        self.assertFalse(recommend(self.data)['ranked_plans'])

    def test_negative_and_nan(self):
        for bad in (-1, float('nan'), float('inf'), True, None):
            self.data['edges'][0]['minutes']=bad
            with self.assertRaises(ValueError):validate(self.data)

    def test_weights_normalize_and_zero_reject(self):
        first=recommend(self.data)['ranked_plans'][0]['score']
        for key in self.data['weights']['study']:self.data['weights']['study'][key]*=100
        self.assertAlmostEqual(first,recommend(self.data)['ranked_plans'][0]['score'])
        self.data['weights']['study']={k:0 for k in self.data['weights']['study']}
        with self.assertRaises(ValueError):validate(self.data)

    def test_late_open_and_early_close(self):
        p=self.data['places'][0]
        p['hours']={'0':[['12:30','13:00']]}
        got=[r for r in recommend(self.data)['ranked_plans'] if r['place']==p['node']][0]
        self.assertEqual((got['activity_start'],got['activity_end']),(750,780))
        self.assertEqual(got['wait_minutes'],19)

    def test_split_hours_not_combined(self):
        p=self.data['places'][0]
        p['hours']={'0':[['12:00','12:20'],['12:30','12:45']]}
        self.assertIsNone(slot(p,0,720,780,21))

    def test_no_meal_without_open_restaurant(self):
        self.data['request']['meal_required']=True
        self.data['places'][-1]['hours']={}
        self.assertFalse(recommend(self.data)['ranked_plans'])

    def test_directed_return_route(self):
        self.data['edges']=[{'from':'강의실A','to':'도서관_가상','minutes':5,'bidirectional':False},
                            {'from':'도서관_가상','to':'강의실B','minutes':7,'bidirectional':False}]
        r=recommend(self.data)['ranked_plans'][0]
        self.assertEqual(r['outbound_path'],['도서관_가상','강의실B'])
        self.data['edges'].pop()
        self.assertFalse(recommend(self.data)['ranked_plans'])

    def test_access_and_impossible_minimum(self):
        self.data['places'][0]['accessible']=False
        self.assertNotEqual(recommend(self.data)['ranked_plans'][0]['place'],'도서관_가상')
        self.data['request']['min_activity']=200
        self.assertFalse(recommend(self.data)['ranked_plans'])

    def test_minimum_boundary(self):
        self.data['request']['min_activity']=66
        self.assertTrue(any(r['place']=='도서관_가상' for r in recommend(self.data)['ranked_plans']))
        self.data['request']['min_activity']=66.1
        self.assertFalse(any(r['place']=='도서관_가상' for r in recommend(self.data)['ranked_plans']))

    def test_end_to_end_against_minute_enumeration(self):
        # 본 알고리즘과 독립적으로 Floyd 거리 및 분 단위 모든 식사·활동 구간을 열거한다.
        self.data['request'].update(meal_required=True)
        self.data['places'][0]['hours']={'0':[['12:15','12:45'],['13:00','13:30']]}
        nodes=self.data['nodes'];inf=math.inf
        d={(a,b):0 if a==b else inf for a in nodes for b in nodes}
        for a,edges in graph_of(self.data).items():
            for b,t in edges:d[a,b]=min(d[a,b],t)
        for k in nodes:
            for i in nodes:
                for j in nodes:d[i,j]=min(d[i,j],d[i,k]+d[k,j])
        best=-1
        for restaurant in self.data['places']:
            if not restaurant['restaurant']:continue
            rn=restaurant['node']
            for m in range(720,811):
                if m < 720+d['강의실A',rn]:continue
                if not any(clock(a)<=m and m+30<=clock(b) for a,b in restaurant['hours']['0']):continue
                for p in self.data['places']:
                    n=p['node'];w=self.data['weights']['study']
                    quality=sum(w[k]*(p['facility']['study'] if k=='facility' else p[k]) for k in w)
                    for a in range(720,811):
                        if a < m+30+d[rn,n]:continue
                        for b in range(a+20,806):
                            if b+d[n,'강의실B']>805:continue
                            if any(clock(x)<=a and b<=clock(y) for x,y in p['hours']['0']):
                                best=max(best,(b-a)*quality)
        self.assertAlmostEqual(best,recommend(self.data)['ranked_plans'][0]['score'])

    def test_wizard_inputs(self):
        answers=['2','A','B','1','A','B','5','y','1','A','n','y']
        answers+=['09:00-18:00']*7+['1','1','1','1','1','1','직접 조사 기록']
        answers+=['1']*12+['A','B','0','12:00','13:00','study','5','10','n']
        with patch('builtins.input',side_effect=answers),patch('builtins.print'):
            data=wizard()
        self.assertTrue(recommend(data)['ranked_plans'])


if __name__=='__main__':unittest.main()
