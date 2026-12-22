import unittest
from unittest.mock import patch
from pathlib import Path
from backend import formula,main,media
from backend.schema import KeyFormula,Preferences,Contribution,Evidence

class FormulaTests(unittest.TestCase):
    def setUp(self):
        self.formula=KeyFormula(page=1,number='12',evidence='where ε_t is independent of x_t.',
            lhs='x_{t-1}=',terms=[dict(latex='x_t',label='State',explanation='Current state')])
        c=Contribution(id='c'*32,title='One step',description='A single update',source='author-stated',
            evidence=Evidence(page=2,verified=True,quote='One step replaces multiple updates.'))
        self.p=dict(paper=dict(pages=[dict(number=1,text='Intro'),dict(number=2,
            text='x = y\n(12)\nwhere ϵt is independent of xt.')],figures=[],title='Test paper',sections=[]),
            contributions=[c.model_dump()],prefs=Preferences().model_dump(),scenes=[])
    def test_resolve_pdf_page_and_reject_wrong_number(self):
        self.assertTrue(formula.locate(self.formula,self.p,[1,2]))
        self.assertEqual(2,self.formula.page)
        self.formula.number='11'
        self.assertFalse(formula.locate(self.formula,self.p,[1,2]))
        self.formula.number='12'
        self.formula.evidence='An unsupported quote.'
        self.assertFalse(formula.locate(self.formula,self.p,[1,2]))
    def test_invalid_tex(self):
        self.assertTrue(formula.valid_tex(self.formula))
        self.formula.lhs='x_{'
        self.assertFalse(formula.valid_tex(self.formula))
    def test_first_after_overview_and_sync(self):
        from backend import overview
        steps=[dict(label=t,shape='rounded',visual='state',explanation='Start here',incoming_action='') for t in ('A','B','C')]
        self.p['overview']=overview.opening(overview.Review(headline='Overview',insight='One flow',steps=steps,additions=[]))
        source=Path('storage/samples/ddim.pdf')
        with patch.object(formula.reason,'claude',return_value=formula.Choice(title='Update',takeaway='Why',formula=self.formula)):
            self.p['key_formula']=formula.plan(self.p,source)
        with patch.object(main.wording,'compose',return_value=[{}]),patch.object(main.claims,'related_figures',return_value=[]):
            scenes=main.contribution_plan(self.p,[])
            scenes=main.contribution_plan(self.p,scenes,True)
        self.assertEqual(len(scenes),3)
        self.assertEqual(scenes[1]['formula']['page'],2)
        self.assertEqual(scenes[0]['diagram']['source_figure'],'paper-overview')
        self.assertLessEqual(media.INTRO_FRAMES+sum(round(s['duration']*30)-18 for s in scenes),80*30)
