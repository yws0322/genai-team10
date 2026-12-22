import unittest
from unittest.mock import patch
from backend import overview
from backend.schema import Evidence


class CoverageTests(unittest.TestCase):
    def test_long_paper_keeps_every_page_and_conclusion(self):
        pages=[dict(number=n,text='start '+('data '*1200)+' conclusion') for n in range(1,101)]
        result=overview.pages(dict(pages=pages))
        self.assertEqual(list(result),list(range(1,101)))
        self.assertTrue(all(s.startswith('start') and s.endswith('conclusion') for s in result.values()))
        self.assertLessEqual(sum(map(len,result.values())),40500)

    def test_result_without_intro_anchor_is_added_once(self):
        quote='The result improves on the reference method.'
        item=dict(title='Result',description=quote,category='finding',page=8,quote=quote,figures=['valid','bogus'])
        review=overview.Review(headline='Workflow',insight='Mechanism',steps=[
            dict(label=name,shape='rounded',visual='state',explanation=name,incoming_action='')
            for name in ('Input','Process','Output')],additions=[item,item])
        p=dict(prefs=dict(audience='Researchers'),paper=dict(title='Test',pages=[],figures=[dict(id='valid')]))
        found=[]
        with patch.object(overview.reason,'claude',return_value=review),patch.object(
                overview.paper,'ground',return_value=Evidence(page=8,quote=quote,verified=True)):
            overview.audit(p,found,None)
        self.assertEqual(len(found),1)
        self.assertEqual(found[0]['figures'],['valid'])
        self.assertTrue(found[0]['selected'])
        self.assertEqual(p['overview']['diagram']['source_figure'],'paper-overview')
