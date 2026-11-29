"""가상 사례 비교를 재현. 실제 사용자 만족도는 별도로 기록한다."""
import argparse
import csv
import json
from pathlib import Path
from planner import recommend, baselines


def run(scenarios):
    rows = []
    for scenario in scenarios:
        result = recommend(scenario['data'])
        for name in ('proposed', 'nearest_from_start', 'least_total_walk'):
            plan = baselines(result).get(name)
            row = {'scenario': scenario['name'], 'method': name, 'feasible': bool(plan)}
            for field in ('place','activity_minutes','walk_minutes','wait_minutes','quality','score'):
                row[field] = plan[field] if plan else ''
            row['meal'] = (plan['meal'] or {}).get('place','') if plan else ''
            rows.append(row)
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='동일한 제약 아래 세 방법을 비교')
    parser.add_argument('--scenarios', type=Path, default=Path(__file__).with_name('scenarios.json'))
    parser.add_argument('--output', type=Path, default=Path('evaluation_results.csv'))
    args = parser.parse_args()
    try:
        rows = run(json.loads(args.scenarios.read_text(encoding='utf-8')))
        with args.output.open('w', encoding='utf-8-sig', newline='') as f:
            writer=csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader();writer.writerows(rows)
        print(f'{len(rows)}개 비교 행 저장: {args.output}')
    except (ValueError, KeyError, TypeError, OSError, IndexError) as e:
        parser.exit(2, f'평가 입력 오류: {e}\n')
