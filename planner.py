"""공강을 잡아라! Python 3.10+ 표준 라이브러리만 사용. README.md 참조."""
from __future__ import annotations
import argparse
import csv
import heapq
import json
import math
from pathlib import Path

TASKS = ('study', 'laptop', 'rest')
FEATURES = ('quiet', 'uncrowded', 'facility', 'preference')


def number(value, label, low=0, high=math.inf):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{label}: {low}~{high} 범위의 유한한 숫자를 입력하세요.')
    return value


def clock(text):
    try:
        if not isinstance(text, str) or len(text) != 5 or text[2] != ':' or not (text[:2] + text[3:]).isdigit():
            raise ValueError('HH:MM')
        h, m = map(int, text.split(':'))
        if 0 <= h <= 23 and 0 <= m <= 59 or h == 24 and m == 0:
            return 60 * h + m
    except (ValueError, TypeError, AttributeError):
        pass
    raise ValueError(f'잘못된 시각: {text!r}. HH:MM 형식(00:00~24:00)을 사용하세요.')


def hhmm(minutes):
    # 계산은 실수 분을 보존하고 표시는 분 단위로 반올림한다.
    n = round(minutes)
    return f'{n // 60:02d}:{n % 60:02d}'


def validate(data):
    nodes = data.get('nodes')
    if not isinstance(nodes, list) or not nodes or any(not isinstance(n, str) or not n.strip() for n in nodes) or len(set(nodes)) != len(nodes):
        raise ValueError('nodes: 중복 없는 장소 이름 목록을 입력하세요.')
    for edge in data['edges']:
        if edge['from'] not in nodes or edge['to'] not in nodes:
            raise ValueError('edges: nodes에 없는 정점입니다.')
        number(edge['minutes'], '도보 이동 시간')
        if type(edge['bidirectional']) is not bool:
            raise ValueError('bidirectional은 true 또는 false입니다.')
    names = []
    for place in data['places']:
        if place['node'] not in nodes or place['node'] in names:
            raise ValueError('places: 정점이 없거나 장소가 중복되었습니다.')
        names.append(place['node'])
        if type(place['restaurant']) is not bool or type(place['accessible']) is not bool:
            raise ValueError('restaurant, accessible은 true 또는 false입니다.')
        if not isinstance(place['source_note'], str) or not place['source_note'].strip():
            raise ValueError('장소별 source_note에 조사 날짜·시간대·정보 출처를 기록하세요.')
        for key in ('quiet', 'uncrowded', 'preference'):
            number(place[key], key, 0, 1)
        for task in TASKS:
            number(place['facility'][task], f'facility.{task}', 0, 1)
        for day, windows in place['hours'].items():
            if day not in [str(i) for i in range(7)]:
                raise ValueError('요일 키는 0(월)~6(일)입니다.')
            previous = -1
            for opening, closing in sorted(windows):
                a, b = clock(opening), clock(closing)
                if a >= b or a < previous:
                    raise ValueError('영업 구간은 같은 날 안에서 겹치지 않도록 입력하세요.')
                previous = b
    q = data['request']
    if q['start'] not in nodes or q['end'] not in nodes:
        raise ValueError('출발·도착 정점을 확인하세요.')
    if q['task'] not in TASKS:
        raise ValueError('task는 study, laptop, rest 중 하나입니다.')
    if type(q['weekday']) is not int or not 0 <= q['weekday'] <= 6:
        raise ValueError('weekday는 0~6 정수입니다.')
    if clock(q['start_time']) >= clock(q['end_time']):
        raise ValueError('같은 날의 종료 시각이 시작 시각보다 늦어야 합니다.')
    number(q['buffer'], '수업 준비 여유 시간')
    number(q['min_activity'], '최소 활동 시간', 0.01)
    if q['meal_required']:
        number(q['meal_minutes'], '식사 시간', 0.01)
    if type(q['meal_required']) is not bool:
        raise ValueError('meal_required는 true 또는 false입니다.')
    for task in TASKS:
        w = data['weights'][task]
        if set(w) != set(FEATURES):
            raise ValueError(f'weights.{task}: {FEATURES}를 모두 입력하세요.')
        for key in FEATURES:
            number(w[key], f'weights.{task}.{key}')
        if task == q['task'] and sum(w.values()) <= 0:
            raise ValueError('선택한 작업의 가중치 중 하나 이상이 양수여야 합니다.')


def graph_of(data, reverse=False):
    graph = {n: [] for n in data['nodes']}
    def add(a, b, w):
        if reverse:
            a, b = b, a
        graph[a].append((b, w))
    for e in data['edges']:
        add(e['from'], e['to'], e['minutes'])
        if e['bidirectional']:
            add(e['to'], e['from'], e['minutes'])
    return graph


def dijkstra(graph, start):
    """인접 리스트 + 최소 힙. dist와 최단 경로 복원용 부모 사전을 반환한다."""
    dist = {n: math.inf for n in graph}
    parent = {}
    dist[start] = 0
    heap = [(0, start)]
    while heap:
        cost, u = heapq.heappop(heap)
        if cost > dist[u]:
            continue
        for v, w in graph[u]:
            new = cost + w
            if new < dist[v]:
                dist[v], parent[v] = new, u
                heapq.heappush(heap, (new, v))
    return dist, parent


def path_to(parent, start, end):
    route = [end]
    while route[-1] != start:
        if route[-1] not in parent:
            return []
        route.append(parent[route[-1]])
    return route[::-1]


def slot(place, weekday, arrival, deadline, minimum):
    """운영 구간 하나 안에서 확보 가능한 최장 연속 체류 구간. 동률이면 이른 구간."""
    options = []
    for opening, closing in place['hours'].get(str(weekday), []):
        a, b = max(arrival, clock(opening)), min(deadline, clock(closing))
        if b - a + 1e-9 >= minimum:
            options.append((a, b))
    return min(options, key=lambda p: (-(p[1] - p[0]), p[0])) if options else None


def meal_slot(place, weekday, arrival, duration):
    """이른 식사 완료가 뒤 활동 시간의 상한을 최대화한다."""
    starts = [max(arrival, clock(a)) for a, b in place['hours'].get(str(weekday), [])
              if max(arrival, clock(a)) + duration <= clock(b)]
    return min(starts) if starts else None


def recommend(data):
    validate(data)
    q = data['request']
    graph = graph_of(data)
    ds, ps = dijkstra(graph, q['start'])
    # 역방향 그래프에서 다음 강의실을 출발점으로 탐색한다.
    de, pe = dijkstra(graph_of(data, reverse=True), q['end'])
    begin = clock(q['start_time'])
    deadline = clock(q['end_time']) - q['buffer']
    w = data['weights'][q['task']]
    scale = sum(w.values())
    results, rejected = [], []
    restaurants = [p for p in data['places'] if p['restaurant'] and p['accessible']]
    meal_cache = {}
    if q['meal_required']:
        for r in restaurants:
            if math.isfinite(ds[r['node']]):
                t = meal_slot(r, q['weekday'], begin + ds[r['node']], q['meal_minutes'])
                if t is not None:
                    meal_cache[r['node']] = (r, t, *dijkstra(graph, r['node']))
    for p in data['places']:
        node = p['node']
        if not p['accessible']:
            rejected.append({'place': node, 'reason': '이용 권한 없음'})
            continue
        qualities = {k: p[k] for k in ('quiet', 'uncrowded', 'preference')}
        qualities['facility'] = p['facility'][q['task']]
        quality = sum(w[k] * qualities[k] for k in FEATURES) / scale
        candidates = []
        if not q['meal_required']:
            if math.isfinite(ds[node]):
                candidates.append((begin + ds[node], ds[node], path_to(ps, q['start'], node), None))
        else:
            for rnode, (r, t, dr, pr) in meal_cache.items():
                if math.isfinite(dr[node]):
                    first = path_to(ps, q['start'], rnode)
                    second = path_to(pr, rnode, node)
                    meal = {'place': rnode, 'start': t, 'end': t + q['meal_minutes'],
                            'wait': t - begin - ds[rnode], 'source_note': r['source_note']}
                    candidates.append((t + q['meal_minutes'] + dr[node], ds[rnode] + dr[node], first + second[1:], meal))
        for arrival, inbound, route, meal in candidates:
            if not math.isfinite(de[node]):
                continue
            interval = slot(p, q['weekday'], arrival, deadline - de[node], q['min_activity'])
            if interval is None:
                continue
            a, b = interval
            duration = b - a
            home = path_to(pe, q['end'], node)[::-1]
            wait = a - arrival + (meal['wait'] if meal else 0)
            results.append({'place': node, 'meal': meal, 'quality': quality,
                            'components': qualities, 'score': duration * quality,
                            'activity_minutes': duration, 'activity_start': a, 'activity_end': b,
                            'walk_minutes': inbound + de[node], 'inbound_minutes': inbound,
                            'wait_minutes': wait, 'arrival_next': b + de[node],
                            'inbound_path': route, 'outbound_path': home,
                            'source_note': p['source_note']})
        if not any(r['place'] == node for r in results):
            rejected.append({'place': node, 'reason': '경로가 없거나 운영·식사·최소 활동 시간 조건을 충족하지 못함'})
    # 가능한 식당과 활동 장소 조합을 모두 비교하여 점수가 가장 높은 계획을 찾는다.
    results.sort(key=lambda r: (-r['score'], r['walk_minutes'], r['activity_start'], r['place'], (r['meal'] or {}).get('place', '')))
    return {'request': q, 'ranked_plans': results, 'rejected': rejected,
            'assumptions': ['이동 시간과 적합도는 입력한 대상 시간대 동안 일정',
                            '같은 날, 한 활동 장소에서 연속 체류. 식사는 활동 전에 한 번',
                            '혼잡도는 좌석 확보 확률이나 대기 시간을 보장하지 않음']}


def baselines(result):
    plans = result['ranked_plans']
    if not plans:
        return {}
    return {
        'proposed': plans[0],
        'nearest_from_start': min(plans, key=lambda r: (r['inbound_minutes'], r['walk_minutes'], r['place'])),
        'least_total_walk': min(plans, key=lambda r: (r['walk_minutes'], r['inbound_minutes'], r['place']))}


def show(result):
    print('\n【추천 결과】시각은 분 단위 반올림. 점수는 설계상 비교 지표입니다.')
    seen = set()
    for r in result['ranked_plans']:
        if r['place'] in seen:
            continue
        seen.add(r['place'])
        print(f"\n{len(seen)}. {r['place']} / {r['score']:.2f}점 / 적합도 {r['quality']:.3f}")
        print('  이동: ' + ' → '.join(r['inbound_path']) + ' / ' + ' → '.join(r['outbound_path']))
        if r['meal']:
            m = r['meal']
            print(f"  식사: {m['place']} {hhmm(m['start'])}~{hhmm(m['end'])}")
        print(f"  활동: {hhmm(r['activity_start'])}~{hhmm(r['activity_end'])} ({r['activity_minutes']:.1f}분)")
        print(f"  총도보 {r['walk_minutes']:.1f}분 / 대기 {r['wait_minutes']:.1f}분 / 다음 강의실 도착 {hhmm(r['arrival_next'])}")
        print(f"  근거: {r['source_note']}")
        if len(seen) >= 3:
            break
    if not seen:
        print('조건에 맞는 장소가 없습니다. 공강 길이, 식사 시간, 운영 시간과 연결 경로를 확인하세요.')
    for r in result['rejected']:
        print(f"  제외: {r['place']} ({r['reason']})")


def ask(prompt, parse=str):
    while True:
        try:
            return parse(input(prompt + ': ').strip())
        except (ValueError, KeyError, TypeError) as e:
            print(f'다시 입력하세요. {e}')


def bounded(lo, hi):
    def parse(s):
        return number(float(s), '입력', lo, hi)
    return parse


def positive_int(s):
    n = int(s)
    if n < 1:
        raise ValueError('1 이상의 정수')
    return n


def yes(s):
    if s.lower() not in ('y', 'n'):
        raise ValueError('y 또는 n')
    return s.lower() == 'y'


def time_input(s):
    clock(s)
    return s


def wizard():
    print('실제 값은 직접 입력합니다. 시간은 HH:MM, 요일은 월=0~일=6입니다.')
    nodes = []
    for _ in range(ask('경유 지점을 포함한 정점 수', positive_int)):
        while True:
            name = ask('정점 이름')
            if name and name not in nodes:
                nodes.append(name)
                break
            print('비어 있거나 중복된 이름입니다.')
    def node(s):
        if s not in nodes:
            raise ValueError('등록된 정점: ' + ', '.join(nodes))
        return s
    edges = []
    for _ in range(ask('보행로 수(0도 가능)', lambda s: int(number(int(s), '보행로 수')))):
        edges.append({'from': ask('출발 정점', node), 'to': ask('도착 정점', node),
                      'minutes': ask('편도 도보 시간(분)', bounded(0, math.inf)),
                      'bidirectional': ask('양방향 이동 시간이 같은가요? y/n', yes)})
    places = []
    for _ in range(ask('활동 장소·식당 수', positive_int)):
        p = {'node': ask('장소 정점', node), 'restaurant': ask('식사 가능한 장소인가요? y/n', yes),
             'accessible': ask('사용자에게 이용 권한이 있나요? y/n', yes)}
        p['hours'] = {}
        print('각 요일의 구간을 09:00-12:00,13:00-18:00 형식으로 입력. 휴무는 빈칸. 자정 종료는 24:00.')
        for day in range(7):
            def windows(s):
                if not s:
                    return []
                out = [x.strip().split('-') for x in s.split(',')]
                end = -1
                for pair in sorted(out):
                    if len(pair) != 2 or clock(pair[0]) >= clock(pair[1]) or clock(pair[0]) < end:
                        raise ValueError('겹치지 않는 시작-종료 구간을 입력하세요.')
                    end = clock(pair[1])
                return out
            p['hours'][str(day)] = ask(f'요일 {day} 운영 시간', windows)
        for key, label in [('quiet', '조용함'), ('uncrowded', '좌석 여유'), ('preference', '개인 선호')]:
            p[key] = ask(label + ' 점수(0~1, 클수록 좋음)', bounded(0, 1))
        p['facility'] = {task: ask(f'{task} 시설 적합도(0~1)', bounded(0, 1)) for task in TASKS}
        p['source_note'] = ask('조사 날짜·대상 시간대·출처(필수)')
        places.append(p)
    weights = {}
    print('가중치는 합이 1이 아니어도 자동 정규화합니다. 작업별 하나 이상은 양수여야 합니다.')
    for task in TASKS:
        weights[task] = {k: ask(f'{task} / {k} 가중치', bounded(0, math.inf)) for k in FEATURES}
    q = {'start': ask('직전 수업 정점', node), 'end': ask('다음 수업 정점', node),
         'weekday': ask('요일 0~6', lambda s: int(number(int(s), '요일', 0, 6))),
         'start_time': ask('직전 수업 종료 시각', time_input), 'end_time': ask('다음 수업 시작 시각', time_input),
         'task': ask('작업 study/laptop/rest', lambda s: s if s in TASKS else (_ for _ in ()).throw(ValueError('작업 이름 확인'))),
         'buffer': ask('다음 수업 준비 여유(분)', bounded(0, math.inf)),
         'min_activity': ask('최소 연속 활동 시간(분)', bounded(0.01, math.inf)),
         'meal_required': ask('활동 전에 식사가 필요한가요? y/n', yes)}
    q['meal_minutes'] = ask('식사 시간(분)', bounded(0.01, math.inf)) if q['meal_required'] else 30
    data = {'data_kind': 'user_entered', 'nodes': nodes, 'edges': edges, 'places': places, 'weights': weights, 'request': q}
    validate(data)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, help='사용자 JSON 입력 파일')
    parser.add_argument('--wizard', action='store_true', help='대화형 직접 입력')
    parser.add_argument('--save-input', type=Path, help='대화형 입력 JSON 저장')
    parser.add_argument('--output', type=Path, help='추천 결과 JSON 저장')
    parser.add_argument('--compare', type=Path, help='동일 제약 아래 기준 방법 비교 CSV 저장')
    args = parser.parse_args()
    if args.wizard and args.input:
        parser.error('--wizard와 --input 중 하나만 지정하세요.')
    try:
        data = json.loads(args.input.read_text(encoding='utf-8')) if args.input else wizard()
        result = recommend(data)
        if args.save_input:
            args.save_input.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        show(result)
        if args.output:
            args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
        if args.compare:
            with args.compare.open('w', newline='', encoding='utf-8-sig') as f:
                fields = ['method', 'place', 'meal', 'activity_minutes', 'walk_minutes', 'wait_minutes', 'quality', 'score']
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                for method, row in baselines(result).items():
                    writer.writerow({**{k: row[k] for k in fields if k not in ('method', 'meal')},
                                     'method': method, 'meal': (row['meal'] or {}).get('place', '')})
    except (ValueError, KeyError, TypeError, OSError) as e:
        parser.exit(2, f'입력 또는 파일 오류: {e}\nREADME.md와 input_template.json을 확인하세요.\n')
    except (EOFError, KeyboardInterrupt):
        parser.exit(1, '\n입력을 종료했습니다.\n')


if __name__ == '__main__':
    main()
