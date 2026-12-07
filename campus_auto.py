"""Automatic gap planning with explicit routing and suitability model defaults.

This module never writes model-generated times, scores, or indoor coordinates to
CampusStore. User observations override model scores when present.
"""
from __future__ import annotations

import math
import re

from campus import DEFAULT_WEIGHTS
from planner import FEATURES, TASKS, clock, dijkstra, graph_of, number, path_to, recommend
from snu_catalog import MIN_GAP_MINUTES
from campus_purposes import PURPOSES

# These are product policy values, not surveyed measurements of these facilities.
# Teaching buildings are fallback study locations, rather than verified reading rooms.
PROFILES = {
    'library': (.9, .6, .8, (1, .9, .45)),
    'study_space': (.8, .6, .75, (.95, .95, .5)),
    'student_space': (.55, .6, .7, (.65, .75, .9)),
    'department_room': (.65, .6, .75, (.8, .8, .85)),
    'club_room': (.45, .6, .7, (.5, .65, .9)),
    'cafe': (.45, .5, .75, (.65, .85, .85)),
    'study_building': (.4, .5, .35, (.35, .35, .3)),
    'cultural': (.4, .55, .6, (.25, .45, .8)),
    'sports': (.2, .6, .65, (.1, .1, .8)),
    'outdoor': (.45, .6, .65, (.25, .2, .85)),
    'restaurant': (.25, .45, .6, (.25, .35, .7)),
    'other': (.5, .5, .5, (.5, .5, .5)),
}
NON_GWANAK = re.compile(r'연건|평창|시흥|수원|병원|(?<!\w)[#*]')


def _room_number(label, buildings, meeting=None):
    """Resolve only an exact known building prefix; never geocode a guessed name."""
    meeting = meeting if isinstance(meeting, dict) else {}
    context = ' '.join(str(meeting.get(k) or '') for k in ('campus', 'room', 'raw_room'))
    if NON_GWANAK.search(label + ' ' + context):
        return None, '관악캠퍼스 외 강의실은 자동 연결하지 않습니다.'
    if meeting.get('location_known') is False:
        return None, '수업 자료에서 강의실 위치가 미지정입니다.'
    raw = meeting.get('room') or meeting.get('raw_room')
    if raw:
        if not isinstance(raw, str):
            return None, '강의실 원문 형식을 확인하세요.'
        raw = re.sub(r'\(무선랜제공\)\s*$', '', raw).strip()
        raw = re.sub(r'^\(관악\)\s*', '', raw)
        matches = [num for num in buildings if raw == num or
                   re.fullmatch(re.escape(num) + r'-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*', raw)]
        if matches:
            return max(matches, key=len), '수업 원문의 알려진 건물번호를 정확히 연결했습니다.'
    text = re.sub(r'^\(?관악(?:캠퍼스)?\)?\s*', '', label.strip())
    explicit = re.fullmatch(r'(\d+(?:-\d+)?)동(?:\s*[A-Za-z0-9-]+호)?', text)
    if explicit:
        num = explicit[1]
        return (num, '강의실 표기의 건물번호를 정확히 연결했습니다.') if num in buildings else (None, '표시된 건물번호를 지도에서 찾지 못했습니다. 수업 강의실 원문을 확인하세요.')
    matches = [num for num in buildings if re.fullmatch(re.escape(num) + r'-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*', text)]
    if matches:
        return max(matches, key=len), '강의실 원문의 알려진 건물번호를 정확히 연결했습니다.'
    return None, '정확한 건물번호를 확인할 수 없습니다. 강의실과 지도 위치를 직접 연결하세요.'


def resolve_classroom(label, state, *, meeting=None, indoor_minutes=2):
    if not isinstance(label, str) or not label.strip():
        return {'resolved': False, 'label': label, 'reason': '강의실이 비어 있습니다.'}
    places = {p['id']: p for p in state['places']}
    for binding in state['bindings']:
        if binding['room'] == label and binding['place_id'] in places:
            return dict(binding, resolved=True, label=label, source='user_binding',
                        reason='사용자가 저장한 강의실 연결을 우선 적용했습니다.')
    if label in places:
        return {'resolved': True, 'label': label, 'place_id': label, 'indoor_minutes': indoor_minutes,
                'source': 'place_id', 'reason': '등록 장소를 직접 선택했습니다.'}
    buildings = {}
    for p in places.values():
        # A located room may retain its parent's number; it is not a second building.
        if p.get('scope') == 'named_space':
            continue
        if p.get('building_number'):
            buildings.setdefault(str(p['building_number']), []).append(p['id'])
    number_text, reason = _room_number(label, buildings, meeting)
    if number_text is None:
        return {'resolved': False, 'label': label, 'reason': reason}
    matches = buildings[number_text]
    if len(matches) != 1:
        return {'resolved': False, 'label': label, 'reason': '같은 건물번호에 여러 위치가 있어 직접 연결이 필요합니다.'}
    p = places[matches[0]]
    return {'resolved': True, 'label': label, 'place_id': p['id'], 'building_number': number_text,
            'indoor_minutes': indoor_minutes, 'source': 'exact_building_number',
            'source_url': p['source_url'], 'reason': reason}


def _profile(record, task, overrides=None):
    purpose=PURPOSES[task]
    base=purpose['base']
    quiet, uncrowded, preference, facility = PROFILES.get(record['category'], PROFILES['other'])
    defaults = {'quiet': quiet, 'uncrowded': uncrowded, 'preference': preference,
                'facility': purpose.get('facility',{}).get(record['category'],dict(zip(TASKS, facility))[base])}
    scores, modeled = {}, []
    for key in FEATURES:
        value = (overrides or {}).get(key)
        if value is None:
            value = (record.get('facility') or {}).get(base) if key == 'facility' else record.get(key)
        if value is None:
            scores[key] = defaults[key]
            modeled.append(key)
        else:
            scores[key] = number(value, key, 0, 1)
    return scores, modeled


def recommend_automatic(store, payload):
    from campus_routing import build_graph

    if not isinstance(payload, dict):
        raise ValueError('공강 요청 객체가 필요합니다.')
    q = {key: payload.get(key) for key in ('start', 'end', 'weekday', 'start_time', 'end_time', 'task')}
    q.update(buffer=payload.get('buffer', 5), min_activity=payload.get('min_activity', 20))
    if q['task'] not in PURPOSES or type(q['weekday']) is not int or not 0 <= q['weekday'] <= 6:
        raise ValueError('요일과 공강 목적을 확인하세요.')
    base_task=PURPOSES[q['task']]['base']
    begin, finish = clock(q['start_time']), clock(q['end_time'])
    if begin >= finish:
        raise ValueError('같은 날의 공강 종료 시각은 시작보다 늦어야 합니다.')
    number(q['buffer'], '수업 준비 시간', 0, 1440)
    number(q['min_activity'], '최소 활동 시간', .01, 1440)
    speed = number(payload.get('speed_m_per_min', 70), '보행 속도', 10, 200)
    classroom_indoor = number(payload.get('classroom_indoor_minutes', 2), '강의실 실내 이동 여유', 0, 120)
    room_indoor = number(payload.get('named_space_indoor_minutes', 2), '공간 실내 이동 여유', 0, 120)
    weights = payload.get('weights')
    if weights is None:
        weights = DEFAULT_WEIGHTS[base_task]
    if not isinstance(weights, dict) or set(weights) != set(FEATURES):
        raise ValueError('중요도는 quiet, uncrowded, facility, preference 네 항목입니다.')
    for key, value in weights.items():
        number(value, key, 0, 100)
    if sum(weights.values()) <= 0:
        raise ValueError('목적 중요도 중 하나 이상을 양수로 입력하세요.')
    limit = payload.get('limit', 10)
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError('추천 개수는 1~50 정수입니다.')
    selected = payload.get('place_ids')
    if selected is not None and (not isinstance(selected, list) or any(not isinstance(i, str) for i in selected)):
        raise ValueError('후보 장소는 ID 배열입니다.')
    respect = payload.get('respect_availability', False)
    if type(respect) is not bool:
        raise ValueError('운영시간·권한 반영 여부는 true 또는 false입니다.')
    state = store.overview()
    places = {p['id']: p for p in state['places']}
    candidates = {p['id']: p for p in state['candidates']}
    if selected is not None and any(i not in candidates for i in selected):
        raise ValueError('등록된 공강 후보를 선택하세요.')
    ratings = payload.get('place_ratings', {})
    if not isinstance(ratings, dict) or any(pid not in candidates for pid in ratings):
        raise ValueError('건물별 평가는 등록된 후보 ID를 키로 갖는 객체입니다.')
    for scores in ratings.values():
        if not isinstance(scores, dict) or set(scores) - set(FEATURES):
            raise ValueError('건물 평가는 집중도·쾌적함·시설·선호도 항목입니다.')
        for key, value in scores.items():
            number(value, key, 0, 1)
    task_ratings = payload.get('task_place_ratings', {})
    if not isinstance(task_ratings, dict) or set(task_ratings) - set(PURPOSES):
        raise ValueError('목적별 평가를 확인하세요.')
    for entries in task_ratings.values():
        if not isinstance(entries, dict) or any(pid not in candidates for pid in entries):
            raise ValueError('목적별 평가의 후보를 확인하세요.')
        for values in entries.values():
            if not isinstance(values, dict) or set(values) - {'preference'}:
                raise ValueError('이용 기록은 선호도에만 반영합니다.')
            for value in values.values():
                number(value, '이용 선호도', 0, 1)
    ranking_weights = payload.get('ranking_weights')
    if ranking_weights is not None:
        if not isinstance(ranking_weights, dict) or set(ranking_weights) != set(FEATURES) | {'travel'}:
            raise ValueError('개인 중요도는 quiet, uncrowded, facility, preference, travel 다섯 항목입니다.')
        for key, value in ranking_weights.items():
            number(value, key, 0, 100)
        weight_sum = sum(ranking_weights.values())
        if weight_sum <= 0:
            raise ValueError('중요도 중 하나 이상을 0보다 크게 설정하세요.')
        ranking_weights = {key: value / weight_sum for key, value in ranking_weights.items()}
        # The existing planner still enforces all time constraints. The personal
        # weighted score is applied to every feasible plan before limiting results.
        weights = {key: ranking_weights[key] for key in FEATURES}
        if not sum(weights.values()):
            weights = DEFAULT_WEIGHTS[base_task]
    resolution = {side: resolve_classroom(q[side], state, meeting=payload.get(side + '_meeting'), indoor_minutes=classroom_indoor)
                  for side in ('start', 'end')}
    assumptions = [
        '자동 추천의 시설 적합도는 카테고리별 모델 기본값이며 실측·사용자 평점이 아닙니다. 저장한 사용자 값이 있으면 우선합니다.',
        '운영시간·이용권한을 반영합니다.' if respect else '운영시간·이용권한 미반영: 공강 시간 전체를 이용 가능한 것으로 계산합니다.',
        f'강의실 실내 이동은 편도 {classroom_indoor:g}분, 위치 미세분화된 실내 후보는 편도 {room_indoor:g}분을 모델 여유로 반영합니다.',
        '수업 시간표와 확인된 건물번호를 연결하며, 다른 캠퍼스·미지정·모호한 강의실은 자동 추정하지 않습니다.',
        '최적 추천은 저장된 지도와 이 추정 모델에서의 비교 결과이며 실시간 길찾기 결과가 아닙니다.',
    ]
    base = {'mode': 'automatic', 'request': q, 'ranked_plans': [], 'rejected': [],
            'missing_bindings': [q[k] for k in ('start','end') if not resolution[k]['resolved']],
            'resolution': resolution, 'direct_trip': None, 'assumptions': assumptions,
            'respect_availability': respect, 'weights': weights, 'candidate_count': len(candidates),
            'ranking_weights': ranking_weights,
            'model_defaults': {'speed_m_per_min': speed, 'classroom_indoor_minutes': classroom_indoor,
                               'named_space_indoor_minutes': room_indoor, 'suitability_measured': False}}
    if 'segments' in payload:
        from campus_segments import normalize_segments
        normalize_segments(payload['segments'], q['start_time'], q['end_time'])
    if finish - begin <= MIN_GAP_MINUTES:
        base.update(gap_not_eligible=True, gap_issue='20분 이하의 빈 시간은 공강 추천에서 제외합니다.')
        return base
    if base['missing_bindings']:
        return base
    endpoints = [{'id': p['id'], 'name': p['name'], 'lat': p['lat'], 'lng': p['lng'], 'source_url': p.get('source_url')} for p in places.values()]
    routing = build_graph(state, endpoints=endpoints, speed_m_per_min=speed, include_roads=True,
                          max_connector_m=150, indoor_minutes=0, main_component_fallback=True)
    nodes = {n['id']: n for n in routing['nodes']}
    edges = list(routing['edges'])
    # Never assume all routing providers return endpoints with no adjacent edge.
    for p in endpoints:
        nodes.setdefault(p['id'], p)
    assumptions.extend(routing.get('metadata', {}).get('assumptions', []))
    if routing.get('metadata', {}).get('notice'):
        assumptions.append(routing['metadata']['notice'])
    for side in ('start', 'end'):
        nodes['__auto_' + side] = {'id': '__auto_' + side, 'name': q[side]}
    edges.extend([
        {'from':'__auto_start', 'to':resolution['start']['place_id'], 'minutes':resolution['start']['indoor_minutes'], 'bidirectional':False, 'kind':'indoor_model'},
        {'from':resolution['end']['place_id'], 'to':'__auto_end', 'minutes':resolution['end']['indoor_minutes'], 'bidirectional':False, 'kind':'indoor_model'},
    ])
    if 'segments' in payload:
        from campus_segments import recommend_segments
        return recommend_segments(payload, base, state, nodes, edges)
    planner_places, details, rejected = [], {}, []
    for cid, record in candidates.items():
        if selected is not None and cid not in selected:
            continue
        if record.get('purposes') and base_task not in record['purposes'] and not (ranking_weights is not None and selected is not None):
            rejected.append({'place_id':cid,'place':record['name'],'reason':'선택한 공강 목적과 맞지 않는 시설 종류'})
            continue
        anchor = cid if cid in places else record.get('parent_place_id')
        if anchor not in places:
            rejected.append({'place_id':cid,'place':record['name'],'reason':'위치를 연결할 교내 건물 정보가 없습니다.'})
            continue
        if respect and (record.get('accessible') is not True or not isinstance(record.get('hours'), dict) or str(q['weekday']) not in record['hours']):
            rejected.append({'place_id':cid,'place':record['name'],'reason':'운영시간·이용권한 미확인'})
            continue
        scores, modeled = _profile(record, q['task'], dict(task_ratings.get(q['task'], {}).get(cid, {}), **ratings.get(cid, {})))
        virtual = '__auto_candidate:' + cid
        nodes[virtual] = {'id':virtual, 'name':record['name']}
        indoors = room_indoor if record.get('scope') == 'named_space' else 0
        edges.append({'from':anchor,'to':virtual,'minutes':indoors,'bidirectional':True,'kind':'indoor_model'})
        p = dict(node=virtual, accessible=True, restaurant=False,
                 hours=record['hours'] if respect else {str(q['weekday']):[['00:00','24:00']]},
                 quiet=scores['quiet'], uncrowded=scores['uncrowded'], preference=scores['preference'],
                 facility={t:scores['facility'] for t in TASKS},
                 source_note=record.get('source_note') or '카테고리별 모델 기본값 (미실측)')
        planner_places.append(p)
        details[virtual] = {'record':record,'anchor':anchor,'modeled_fields':modeled,'indoor':indoors,
                            'user_rated_fields': list(ratings.get(cid, {}))}
    data = {'nodes':list(nodes),'edges':edges,'places':planner_places,'weights':{t:weights for t in TASKS},
            'request':dict(q,task=base_task,start='__auto_start',end='__auto_end',meal_required=False,meal_minutes=0)}
    result = recommend(data)
    directed = {}
    for edge in edges:
        pair = (edge['from'],edge['to'])
        if pair not in directed or edge['minutes'] < directed[pair]['minutes']:
            directed[pair] = edge
        if edge.get('bidirectional'):
            reverse = dict(edge, **{'from':edge['to'],'to':edge['from']})
            if 'geometry' in reverse:
                reverse['geometry'] = reverse['geometry'][::-1]
            pair = (reverse['from'],reverse['to'])
            if pair not in directed or reverse['minutes'] < directed[pair]['minutes']:
                directed[pair] = reverse
    dist, parent = dijkstra(graph_of(data),'__auto_start')
    direct_minutes = dist['__auto_end']
    if math.isfinite(direct_minutes):
        ids = path_to(parent,'__auto_start','__auto_end')
        base['direct_trip'] = {'minutes':direct_minutes,'arrival':begin+direct_minutes,
            'available_minutes':finish-begin-q['buffer'], 'feasible':begin+direct_minutes<=finish-q['buffer'],
            'estimated': any(directed[(a,b)].get('kind')!='verified' for a,b in zip(ids,ids[1:])),
            'indoor_minutes':resolution['start']['indoor_minutes']+resolution['end']['indoor_minutes'],
            'path':[q['start'],q['end']]}
    if ranking_weights is not None:
        for plan in result['ranked_plans']:
            available = finish - begin - q['buffer']
            travel_score = max(0, min(1, 1 - plan['walk_minutes'] / available))
            plan['ranking_components'] = dict(plan['components'], travel=travel_score)
            plan['score'] = 100 * sum(ranking_weights[key] * value
                                      for key, value in plan['ranking_components'].items())
        result['ranked_plans'].sort(key=lambda p: (-p['score'], p['walk_minutes'], p['place']))
    ranked_plan_count = len(result['ranked_plans'])
    result['ranked_plans'] = result['ranked_plans'][:limit]
    for plan in result['ranked_plans']:
        detail = details[plan['place']]
        record = detail['record']
        plan.update(place_id=record['id'],place=record['name'],category=record['category'],
                    estimated=True, suitability_estimated=bool(detail['modeled_fields']),
                    modeled_score_fields=detail['modeled_fields'], anchor_place_id=detail['anchor'],
                    user_rated_fields=detail['user_rated_fields'],
                    location_status=record.get('location_status'), source_date=record.get('source_date'))
        plan['outbound_minutes'] = plan['walk_minutes'] - plan['inbound_minutes']
        plan['travel_minutes'] = plan['walk_minutes']
        plan['indoor_minutes'] = resolution['start']['indoor_minutes'] + resolution['end']['indoor_minutes'] + 2*detail['indoor']
        plan['outdoor_walk_minutes'] = max(0,plan['travel_minutes']-plan['indoor_minutes'])
        plan['path_coordinates'],plan['route_sources'] = {},[]
        for side in ('inbound','outbound'):
            ids = plan[side+'_path']
            plan[side+'_node_ids'] = ids
            coords=[]
            for a,b in zip(ids,ids[1:]):
                edge=directed[(a,b)]
                if edge.get('geometry'):
                    coords.append(edge['geometry'])
                plan['route_sources'].append(dict(edge,from_name=nodes[a].get('name',a),to_name=nodes[b].get('name',b)))
            plan['path_coordinates'][side]=coords
            plan[side+'_path'] = [q['start'],record['name']] if side=='inbound' else [record['name'],q['end']]
        plan['explanation'] = f"공강 {finish-begin:g}분에서 이동 {plan['travel_minutes']:.1f}분과 준비 {q['buffer']:g}분을 고려한 연속 활동 {plan['activity_minutes']:.1f}분; 목적 적합도 {plan['quality']:.2f}"
        if ranking_weights is not None:
            plan['explanation'] = '건물 평가와 이동 여유에 선택한 중요도를 곱해 합산한 점수입니다. 이동 점수는 준비 시간을 제외한 공강에서 이동에 쓰지 않는 시간의 비율입니다.'
        plan['score_source'] = '모델 기본값과 사용자 입력값' if detail['modeled_fields'] else '사용자가 저장한 평가'
        plan['location_note'] = '상위 건물까지의 경로와 실내 이동 모델을 사용합니다. 호실 좌표를 생성하지 않았습니다.' if record.get('scope')=='named_space' else '건물 대표 위치를 기준으로 계산합니다.'
    for item in result['rejected']:
        record=details[item['place']]['record']
        rejected.append({'place_id':record['id'],'place':record['name'],'reason':item['reason']})
    base.update(ranked_plans=result['ranked_plans'],rejected=rejected,routing_metadata=routing.get('metadata',{}),
                evaluated_candidates=len(planner_places),ranked_plan_count=ranked_plan_count,limit=limit)
    return base
