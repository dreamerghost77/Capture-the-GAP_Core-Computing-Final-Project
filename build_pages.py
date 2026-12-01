"""Build a self-contained GitHub Pages site; no server or third-party CDN needed."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from app import open_campus_store
from campus_auto import PROFILES
from campus import DEFAULT_WEIGHTS, campus_map
from campus_purposes import PURPOSES, browser_purposes
from campus_candidates import build_catalog, load_named_sources
from campus_routing import build_graph
from import_campus_snapshot import DEFAULT_INPUT
from snu_catalog import MIN_GAP_MINUTES, load_catalog

ROOT = Path(__file__).resolve().parent
REPOSITORY = 'https://github.com/dreamerghost77/Capture-the-GAP_Core-Computing-Final-Project'


def build(output):
    output = Path(output).resolve()
    assets=('simple.js','simple.css','pages-engine.js','pages-client.js','pages-worker.js')
    allowed={'index.html','.nojekyll','SOURCES.md','purposes.js',*assets,
             *(f'data/{name}.json' for name in ('catalog','campus','routing','policy'))}
    if output.exists() and any(p.is_file() and p.relative_to(output).as_posix() not in allowed
                               for p in output.rglob('*')):
        raise ValueError('정적 사이트는 다른 파일이 없는 전용 출력 폴더에 생성하세요.')
    # Do not use or publish anyone's local observations or SQLite files.
    build_catalog(DEFAULT_INPUT.read_bytes(), load_named_sources())
    with tempfile.TemporaryDirectory() as directory:
        state = open_campus_store(Path(directory)/'public.sqlite3').overview()
    catalog = {k:v for k,v in load_catalog().items() if not k.startswith('_')}
    graph = build_graph(state, indoor_minutes=0)
    data = output/'data'
    data.mkdir(parents=True, exist_ok=True)
    payloads = {
        'catalog.json': catalog,
        'campus.json': {**{k:state[k] for k in ('places','candidates','bindings','notice')},'map':campus_map(state)},
        'routing.json': graph,
        'policy.json': {'profiles':PROFILES, 'weights':DEFAULT_WEIGHTS,'purposes':PURPOSES,
                        'gap_threshold_minutes':MIN_GAP_MINUTES,
                        'attribution':state['metadata']['source']['attribution'],
                        'source':REPOSITORY+'/tree/main/data/campus_sources'},
    }
    for name,payload in payloads.items():
        (data/name).write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf-8')
    for name in assets:
        shutil.copyfile(ROOT/'web'/name,output/name)
    (output/'purposes.js').write_text(browser_purposes(),encoding='utf-8')
    version_hash=hashlib.sha256()
    for file in sorted(list(data.glob('*.json'))+list(output.glob('*.js'))+list(output.glob('*.css'))):
        version_hash.update(file.read_bytes())
    version=version_hash.hexdigest()[:16]
    html = (ROOT/'web/index.html').read_text(encoding='utf-8')
    html = html.replace('href="/simple.css"',f'href="./simple.css?v={version}"')
    html = html.replace('src="/purposes.js"',f'src="./purposes.js?v={version}"')
    html = html.replace('<script defer src="/simple.js"></script>',
                        f'<script src="./pages-client.js?v={version}"></script><script defer src="./simple.js?v={version}"></script>')
    html = html.replace('href="/"','href="./"')
    html = html.replace('<a href="/advanced">고급 자료 편집</a>',
                        f'<a href="{REPOSITORY}">소스 코드</a>')
    html = html.replace('서울대 관악</span>', '서울대 관악 · 웹 실행</span>')
    (output/'index.html').write_text(html,encoding='utf-8')
    (output/'.nojekyll').write_text('',encoding='utf-8')
    (output/'SOURCES.md').write_text(
        '# Data sources\n\n© OpenStreetMap contributors · ODbL 1.0.\n'
        'Routing data is a geometric estimate, not verified walking directions.\n'
        'Seoul National University map and published student-space facts retain their original identities.\n'
        f'Full provenance, source hashes, license notes and raw snapshots: {REPOSITORY}/tree/main/data/campus_sources\n'
        'https://www.openstreetmap.org/copyright\n'
        'https://opendatacommons.org/licenses/odbl/1-0/\n',encoding='utf-8')
    return {'output':str(output),'courses':len(catalog['courses']),
            'candidates':len(state['candidates']),'graph_nodes':len(graph['nodes']),
            'graph_edges':len(graph['edges'])}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'_site')
    print(json.dumps(build(parser.parse_args().output),ensure_ascii=False))
