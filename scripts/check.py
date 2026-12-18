"""Run a real end-to-end check in a fresh temporary directory on this Mac."""
import sys, tempfile, subprocess, json
from pathlib import Path
from vector_press import convert
with tempfile.TemporaryDirectory() as wd:
    t=Path(wd)
    svg=t/'mark.svg'
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200" width="300" height="200"><rect width="300" height="200" fill="white"/><circle cx="150" cy="85" r="68" fill="#ec5262"/><circle cx="150" cy="85" r="35" fill="white"/></svg>')
    convert(svg,t/'mark.png','--width','600')
    (t/'edits.json').write_text('{"text":[{"x":150,"y":185,"size":18,"value":"PRESS"}]}')
    cmd=[sys.executable,str(Path(__file__).with_name('vector_press.py'))]
    subprocess.run(cmd+['mark.png','--mode','art','--edits','edits.json','--width-mm','90','-o','proof'],cwd=t,check=True)
    data=json.loads((t/'proof/report.json').read_text())
    assert data['size_mm']==[90,60] and not data['svg']['counts'].get('image')
    assert data['exports']['editable.ai']['kinds']['Type']==1
    assert not data['exports']['outlined.pdf']['kinds'].get('Type')
    assert data['exports']['outlined.pdf']['image_markers']==0
    assert not data['svg']['open_subpaths']
    for f in ['review.html','wire.svg','zoom6.png','preview.png','editable.ai','outlined.pdf']:
        assert (t/'proof'/f).stat().st_size>0
    r=data['readback']
    assert r['isolated'] and r['labels_match'] and r['edit_test'] and r['links']==0
    assert all((t/'proof'/f).is_file() for f in ['inventory.json','nodes.png','nodes6.png','art-only.png','text-only.png'])
    assert data['version']=='2.0'
    print('PASS · SVG / editable AI / outlined PDF / physical size / live type / wireframe')
