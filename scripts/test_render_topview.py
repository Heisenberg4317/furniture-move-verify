import copy,json,tempfile,unittest
from pathlib import Path
import xml.etree.ElementTree as ET
from render_topview import render,pixel,NS

class TopviewEvidenceTests(unittest.TestCase):
    def test_stacked_furniture_keeps_all_numbers_visible(self):
        d = copy.deepcopy(self.data)
        original = d['objects'][0]
        d['objects'] = [dict(original, id=str(i)) for i in range(12)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'stack.svg'
            render(d, path)
            root = ET.parse(path).getroot()
            self.assertEqual(root[-1].get('id'), 'furniture-numbers')
            numbers = root[-1].findall(f'{{{NS}}}text')
            self.assertEqual([n.text for n in numbers], list(map(str,range(1,13))))
            for i,n in enumerate(numbers):
                for m in numbers[:i]:
                    self.assertTrue(abs(float(n.get('x'))-float(m.get('x'))) > 7*(len(n.text)+len(m.text))+6
                                    or abs(float(n.get('y'))-float(m.get('y'))) > 24)

    def setUp(self):
        self.data=json.loads((Path(__file__).parent.parent/'assets/example-layout.json').read_text(encoding='utf8'))
    def test_aspect_keeps_common_scale(self):
        x0,y0=pixel([0,0],2);x1,y1=pixel([1,1],2)
        self.assertAlmostEqual((x1-x0)/(y0-y1),2)
        self.assertEqual(pixel([0,0]),(40,790))
    def test_partial_nonrectangular_floor_keeps_wall_gaps(self):
        d=copy.deepcopy(self.data);d['floor_polygon']=[[0,0],[1,0],[1,.6],[.6,.6],[.6,1],[0,1]]
        d['boundary_segments']=[{'points':[[0,1],[.6,1]],'observed':True}]
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'a.svg';render(d,p);root=ET.parse(p).getroot()
            self.assertEqual(len(root.findall(f'{{{NS}}}polyline')),1)
            self.assertEqual(len(root.findall(f'{{{NS}}}polygon')[0].get('points').split()),6)
    def test_assumption_is_visible_without_changing_confidence(self):
        d=copy.deepcopy(self.data);o=d['objects'][0]
        o.update(evidence_basis='prompt_assumed',assumption_note='第二床头柜由指令声明，外观未知')
        o['confidence']['identity']='unknown'
        before=copy.deepcopy(d)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'a.svg';render(d,p)
            self.assertIn('Prompt假定',p.read_text(encoding='utf8'))
        self.assertEqual(d,before)
    def test_assumption_requires_a_basis(self):
        self.data['objects'][0]['evidence_basis']='prompt_assumed'
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(ValueError):render(self.data,Path(t)/'a.svg')

if __name__=='__main__':unittest.main()
