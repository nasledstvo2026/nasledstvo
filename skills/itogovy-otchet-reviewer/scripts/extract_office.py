import sys, zipfile, re
from xml.etree import ElementTree as ET

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'

def wtext(el):
    return ''.join(t.text or '' for t in el.iter(W + 't'))

def extract_docx(path):
    z = zipfile.ZipFile(path)
    root = ET.fromstring(z.read('word/document.xml'))
    body = root.find(W + 'body')
    out = []
    for child in body:
        if child.tag == W + 'p':
            t = wtext(child).strip()
            if t:
                out.append(t)
        elif child.tag == W + 'tbl':
            for tr in child.findall(W + 'tr'):
                cells = []
                for tc in tr.findall(W + 'tc'):
                    cells.append(wtext(tc).strip())
                out.append(' | '.join(cells))
            out.append('')
    return '\n'.join(out)

def extract_pptx(path):
    z = zipfile.ZipFile(path)
    names = [n for n in z.namelist() if re.match(r'ppt/slides/slide\d+\.xml$', n)]
    names.sort(key=lambda n: int(re.search(r'slide(\d+)\.xml$', n).group(1)))
    out = []
    for n in names:
        m = re.search(r'slide(\d+)\.xml$', n)
        out.append('=== SLIDE ' + m.group(1) + ' ===')
        root = ET.fromstring(z.read(n))
        for el in root.iter(A + 't'):
            if el.text and el.text.strip():
                out.append(el.text.strip())
        out.append('')
    return '\n'.join(out)

mode = sys.argv[1]
path = sys.argv[2]
print(extract_docx(path) if mode == 'docx' else extract_pptx(path))
