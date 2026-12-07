"""User duration allocations, Dijkstra distances and an exact layered DP.

Movement into an activity consumes its interval; only the final interval pays
for the return to class and the class buffer. There is no return to class
between activities and no transfer charge when staying at the same place.
"""
import math

from campus import DEFAULT_WEIGHTS
from campus_purposes import PURPOSES
from planner import FEATURES, clock, dijkstra, graph_of, path_to


def normalize_segments(raw, start, end):
    if not isinstance(raw,list) or not 2<=len(raw)<=8:
        raise ValueError('공강은 2~8개 구간으로 나누세요.')
    result=[];previous=clock(start)
    duration_mode=any(isinstance(item,dict) and 'minutes' in item for item in raw)
    for item in raw:
        if not isinstance(item,dict) or not isinstance(item.get('task'),str) or item['task'] not in PURPOSES:
            raise ValueError('각 구간의 목적을 선택하세요.')
        if duration_mode:
            duration=item.get('minutes')
            if type(duration) is not int or not 1<=duration<=1440:
                raise ValueError('각 목적의 시간은 1~1440분 정수로 입력하세요.')
            if 'end_time' in item:raise ValueError('소요시간과 종료 시각을 함께 입력하지 마세요.')
            finish=previous+duration
        else:
            finish=clock(item.get('end_time'))
        if not previous<finish<=clock(end):
            raise ValueError('목적별 시간의 합계가 공강시간을 초과하거나 올바르지 않습니다.')
        result.append({'start_time':f'{previous//60:02d}:{previous%60:02d}',
                       'end_time':f'{finish//60:02d}:{finish%60:02d}','minutes':finish-previous,'task':item['task']})
        previous=finish
    if previous!=clock(end):raise ValueError('목적별 시간의 합계를 전체 공강시간에 맞추세요.')
    return result


def recommend_segments(payload, base, state, nodes, edges):
    from campus_auto import _profile
    segments=normalize_segments(payload['segments'],base['request']['start_time'],base['request']['end_time'])
    base['request']['segments']=segments
    if payload.get('respect_availability'):raise ValueError('분할 추천은 운영시간·권한을 반영하지 않습니다.')
    places={p['id']:p for p in state['places']}
    selected=payload.get('place_ids');ranking=base['ranking_weights'];ratings=payload.get('place_ratings',{})
    room=base['model_defaults']['named_space_indoor_minutes']
    options=[]
    for p in state['candidates']:
        anchor=p['id'] if p['id'] in places else p.get('parent_place_id')
        if anchor in places and (selected is None or p['id'] in selected):
            options.append({'record':p,'anchor':anchor,'inside':room if p.get('scope')=='named_space' else 0})
    options.sort(key=lambda p:p['record']['id'])
    graph=graph_of({'nodes':list(nodes),'edges':edges});cache={}
    directed={}
    for e in edges:
        for edge in ([e,dict(e,**{'from':e['to'],'to':e['from']},geometry=e.get('geometry',[])[::-1])] if e.get('bidirectional') else [e]):
            pair=(edge['from'],edge['to'])
            if pair not in directed or edge['minutes']<directed[pair]['minutes']:directed[pair]=edge
    def route(a,b):
        if a not in cache:cache[a]=dijkstra(graph,a)
        distances,parent=cache[a]
        return distances.get(b,math.inf),parent
    def source_edges(a,b):
        _,parent=route(a,b);ids=path_to(parent,a,b)
        return [directed[x,y] for x,y in zip(ids,ids[1:])]
    def better(a,b):
        return b is None or (-a['value'],a['travel'],a['key'])<(-b['value'],b['travel'],b['key'])
    resolution=base['resolution'];minimum=base['request']['min_activity'];buffer=base['request']['buffer']
    active=[{'option':None,'value':0,'travel':0,'key':(),'steps':[]}]
    for index,segment in enumerate(segments):
        last=index==len(segments)-1
        available=clock(segment['end_time'])-clock(segment['start_time'])-(buffer if last else 0)
        weights=payload.get('weights') or DEFAULT_WEIGHTS[PURPOSES[segment['task']]['base']]
        next_layer=[]
        for option in options:
            p=option['record'];task=PURPOSES[segment['task']]['base']
            if p.get('purposes') and task not in p['purposes'] and not (ranking is not None and selected is not None):continue
            scores,modeled=_profile(p,segment['task'],dict(payload.get('task_place_ratings', {}).get(segment['task'], {}).get(p['id'], {}), **ratings.get(p['id'], {})))
            quality=sum(weights[k]*scores[k] for k in FEATURES)/sum(weights.values())
            best=None
            for previous in active:
                prev=previous['option'];origin=prev['anchor'] if prev else resolution['start']['place_id']
                walk,_=route(origin,option['anchor'])
                inbound=0 if prev and prev['record']['id']==p['id'] else walk+(prev['inside'] if prev else resolution['start']['indoor_minutes'])+option['inside']
                outbound=0
                if last:
                    distance,_=route(option['anchor'],resolution['end']['place_id'])
                    outbound=distance+option['inside']+resolution['end']['indoor_minutes']
                travel=inbound+outbound;activity=available-travel
                if not math.isfinite(travel) or activity+1e-9<minimum:continue
                components=dict(scores,travel=max(0,min(1,1-travel/available)))
                score=100*sum(ranking[k]*components[k] for k in ranking) if ranking else activity*quality
                value=score*available if ranking else score
                step={**segment,'place_id':p['id'],'place':p['name'],'anchor_place_id':option['anchor'],
                      'activity_start':clock(segment['start_time'])+inbound,
                      'activity_end':clock(segment['end_time'])-(buffer if last else 0)-outbound,
                      'activity_minutes':activity,'inbound_minutes':inbound,'outbound_minutes':outbound,
                      'travel_minutes':travel,'score':score,'quality':quality,'ranking_components':components,
                      'origin':origin,'modeled_score_fields':modeled}
                proposal={'option':option,'value':previous['value']+value,'travel':previous['travel']+travel,
                          'key':previous['key']+(p['id'],),'steps':previous['steps']+[step]}
                if better(proposal,best):best=proposal
            if best:next_layer.append(best)
        active=next_layer
        if not active:
            base.update(segment_issue=f"{index+1}번째 구간에서 이동 후 최소 {minimum:g}분 활동할 수 있는 전체 동선이 없습니다. 목적별 시간이나 최소 활동시간을 조절하세요.",failed_segment=index)
            return base
    winner=min(active,key=lambda p:(-p['value'],p['travel'],p['key']))
    steps=winner['steps'];all_sources=[];coordinates={'inbound':[],'outbound':[]}
    for index,step in enumerate(steps):
        sources=source_edges(step.pop('origin'),step['anchor_place_id'])
        back=source_edges(step['anchor_place_id'],resolution['end']['place_id']) if index==len(steps)-1 else []
        step['path_coordinates']={'inbound':[e['geometry'] for e in sources if e.get('geometry')],
                                  'outbound':[e['geometry'] for e in back if e.get('geometry')]}
        all_sources.extend(sources+back)
        for side in coordinates:coordinates[side].extend(step['path_coordinates'][side])
    budget=clock(base['request']['end_time'])-clock(base['request']['start_time'])-buffer
    base.update(ranked_plans=[{'segments':steps,'place':' → '.join(s['place'] for s in steps),
        'score':winner['value']/budget if ranking else winner['value'],
        'travel_minutes':winner['travel'],'activity_minutes':sum(s['activity_minutes'] for s in steps),
        'arrival_next':clock(base['request']['end_time'])-buffer,'path_coordinates':coordinates,'route_sources':all_sources}],
        ranked_plan_count=1,segment_optimization='exact_layered_dynamic_programming')
    return base
