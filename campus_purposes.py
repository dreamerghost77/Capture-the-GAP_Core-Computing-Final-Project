"""Shared detailed purposes for Python, the browser UI and GitHub Pages."""
import json

PURPOSES = {
    'study': {'label':'집중 공부', 'base':'study'},
    'reading': {'label':'독서', 'base':'study', 'facility':{'library':1,'study_space':.85,'cultural':.6,'outdoor':.45}},
    'laptop': {'label':'노트북 과제', 'base':'laptop'},
    'group': {'label':'팀플·토론', 'base':'laptop', 'facility':{'library':.3,'study_space':.85,'student_space':1,'department_room':.95,'club_room':.95,'cafe':.8}},
    'online': {'label':'온라인 수업·회의', 'base':'laptop', 'facility':{'library':.4,'study_space':.9,'student_space':.5,'department_room':.85,'cafe':.35,'outdoor':.15}},
    'rest': {'label':'휴식', 'base':'rest'},
    'nap': {'label':'짧은 낮잠', 'base':'rest', 'facility':{'library':.35,'student_space':.85,'department_room':.9,'club_room':.9,'cafe':.2,'outdoor':.3}},
    'meal': {'label':'식사', 'base':'rest', 'facility':{'restaurant':1,'cafe':.7,'student_space':.25,'library':.05,'study_space':.05,'outdoor':.2}},
    'walk': {'label':'산책·가벼운 운동', 'base':'rest', 'facility':{'outdoor':1,'sports':.95,'cultural':.5,'library':.1,'study_space':.1,'study_building':.15}},
}


def browser_purposes():
    return 'window.GapPurposes='+json.dumps(PURPOSES,ensure_ascii=False,separators=(',',':'))+';\n'

