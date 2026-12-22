import unittest
from backend import main,media,priority

class PriorityTest(unittest.TestCase):
    def project(self):
        claims=[dict(id=str(i),title='Additional detail',description='Additional detail',
                     evidence=dict(quote='A supporting observation.',verified=True,page=6),
                     category='method',source='ai-inferred',figures=[],selected=True) for i in range(12)]
        claims[9].update(title='Adaptive sampler',source='author-stated')
        claims[11].update(title='Latency gain',category='finding',evidence=dict(
            quote='Latency fell by 42%.',verified=True,page=7))
        return dict(contributions=claims,prefs=dict(duration=60),paper=dict(abstract='Adaptive sampler. Latency fell by 42%.'))

    def test_main_method_and_result_win_even_at_end(self):
        p=self.project()
        priority.select(p)
        self.assertEqual(12,len(p['contributions']))
        self.assertEqual(5,sum(c['selected'] for c in p['contributions']))
        self.assertTrue(all(p['contributions'][i]['selected'] for i in (9,11)))
        self.assertEqual(sorted(r['rank'] for r in p['priorities'].values()),list(range(1,13)))

    def test_frame_budget_includes_title_and_crossfades(self):
        for n in (5,6,11,30):
            scenes=[dict(duration=14,diagram=dict(source_figure='paper-overview'))]
            scenes.extend(dict(duration=9,statement='Card' if i<2 else '') for i in range(n))
            main.fit_storyboard_clock(scenes,60,True)
            frames=media.INTRO_FRAMES+sum(round(s['duration']*30)-media.TRANSITION_FRAMES for s in scenes)
            self.assertGreaterEqual(frames,60*30)
            self.assertLessEqual(frames,80*30)
