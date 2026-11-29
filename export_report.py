"""수정한 Markdown 보고서를 인쇄용 HTML로 변환. Python 표준 라이브러리만 사용."""
import html
from pathlib import Path
import re


def convert(text):
    out, table, para = [], [], []
    def flush():
        if para:
            out.append('<p>' + html.escape(' '.join(para)) + '</p>')
            para.clear()
    def flush_table():
        if table:
            rows=[]
            for i,line in enumerate(table):
                tag='th' if i==0 else 'td'
                rows.append('<tr>'+''.join(f'<{tag}>{html.escape(s.strip())}</{tag}>' for s in line.strip('|').split('|'))+'</tr>')
            out.append('<table>'+''.join(rows)+'</table>');table.clear()
    for line in text.splitlines()+['']:
        if line.startswith('|'):
            flush()
            if not re.fullmatch(r'[\s|:-]+',line):table.append(line)
            continue
        flush_table()
        if line.strip()=='---':flush();out.append('<div class="page-break"></div>')
        elif not line.strip():flush()
        elif line.startswith('## '):flush();out.append('<h2>'+html.escape(line[3:])+'</h2>')
        elif line.startswith('# '):flush();out.append('<h1>'+html.escape(line[2:])+'</h1>')
        elif re.match(r'^\d+\. ',line):flush();out.append('<p>'+html.escape(line)+'</p>')
        else:para.append(line)
    return '\n'.join(out)


if __name__=='__main__':
    root=Path(__file__).parent
    css='''body {max-width:760px;margin:36px auto;color:#233b48;font:14px/1.8 "Noto Sans CJK KR","Malgun Gothic",sans-serif;} h1 {font-size:26px;color:#112b39;}h2 {font-size:18px;color:#116b77;} table {border-collapse:collapse;width:100%;font-size:12px;}td,th {border:1px solid #c9d6da;padding:8px;text-align:left;} th{background:#eaf1f3;} .page-break{margin-top:60px;} @page{size:A4;margin:18mm;}@media print{body{margin:0;font-size:10pt;max-width:none;}h1{font-size:20pt;}h2{font-size:13pt;}p{orphans:3;widows:3;}table{font-size:9pt;break-inside:avoid;}.page-break{break-before:page;margin:0;}}'''
    body=convert((root/'project_report.md').read_text(encoding='utf-8'))
    (root/'project_report.html').write_text('<!doctype html><html lang="ko"><meta charset="utf-8"><title>공강을 잡아라! 보고서</title><style>'+css+'</style><body>'+body+'</body></html>',encoding='utf-8')
    print('project_report.html 생성. 브라우저에서 열고 인쇄 > PDF로 저장하세요.')
