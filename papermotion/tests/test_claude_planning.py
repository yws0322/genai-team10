import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from backend import main, media, paper, reason, overview
from backend.schema import Action, ContributionDraft, Contributions, FigureScenePlans, Preferences, Storyboard

SAMPLE=Path(__file__).resolve().parents[1]/'storage/samples/ddim.pdf'
STATED=('We propose a sampler that skips steps without any retraining of the network.',
        'We prove that the sampler keeps the marginals of the original process.')


class ClaudePlanningTests(unittest.TestCase):
    """The model is replaced by canned answers; everything around it is real."""

    def test_stated_list_is_enforced_and_figures_are_directed(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            shutil.copy(SAMPLE,folder/'paper.pdf')
            parsed=paper.parse(folder/'paper.pdf',folder)
            parsed['pages'][1]['text']='1 Introduction\nOur contributions are:\n• '+'\n• '.join(STATED)+'\n2 Background\nText.'
            p=dict(id='a'*32,prefs=Preferences(provider='claude',duration=30).model_dump(),paper=parsed,contributions=[],
                   scenes=[],versions={},renders={},export=None,social=None,consistency=[])
            asked=[]
            def answer(project,kind,schema,context,document=None,images=()):
                asked.append((kind,context))
                if schema is Contributions:
                    def draft(title,quote):
                        return ContributionDraft(title=title,description=quote,source='author-stated',category='method',visualization='',
                                                 page=2,quote=quote,anchor_page=2,anchor_quote=quote,figures=['f2-1'])
                    # One stated item is missing and one claim is invented.
                    return Contributions(items=[draft('Skip steps, no retraining',STATED[0]),draft('Invented','A claim nobody made in this paper.')])
                if schema is overview.Review:
                    self.assertIn(parsed['pages'][-1]['number'],context['pages'])
                    def addition(quote):
                        return dict(title='Result',description=quote,quote=quote,category='finding',figures=[],page=2)
                    return overview.Review(headline='A shorter chain',insight='One network',
                        steps=[dict(label=n,visual='state',shape='rounded',incoming_action='step',
                                    explanation='Now show '+n) for n in ['Noise','Process','Sample']],
                        additions=[addition(STATED[0]),addition('This is not present in the paper.')])
                if schema is main.formula.Choice:
                    return main.formula.Choice(title="",takeaway="",formula=None)
                if schema is Storyboard:
                    return Storyboard(scenes=[])
                return FigureScenePlans(scenes=[dict(scene_id=c['scene_id'],diagram=None,motion=dict(acts=[dict(parts=[len(c['parts'])-1])]))
                                                for c in context['clips']])
            run=lambda action:main.execute(p,Action(action=action),threading.Event(),lambda *_:None)
            with mock.patch.object(reason,'claude',answer),mock.patch.object(media,'project_dir',lambda _:folder):
                run('extract')
                self.assertEqual(list(STATED),[c['evidence']['quote'] for c in p['contributions']])
                self.assertEqual('Skip steps, no retraining',p['contributions'][0]['title'])
                self.assertEqual(list(STATED),[c['quote'] for c in asked[0][1]['author_contributions']])
                run('storyboard')
            self.assertEqual(3,len(p['scenes']))
            first=p['scenes'][0]
            self.assertEqual(2,len(first['diagram']['edges']))
            self.assertFalse(first['contribution_ids'])
            self.assertIsNone(first['figure'])
            self.assertEqual(first,main.safe_scene(p,first))
            synced=main.contribution_plan(p,p['scenes'],preserve_extras=True)
            self.assertEqual([first['id']],[s['id'] for s in synced if not s['contribution_ids']])
            total=media.INTRO_FRAMES+sum(round(s['duration']*30)-media.TRANSITION_FRAMES for s in synced)
            self.assertEqual(total,30*30)
            for scene in p['scenes'][1:]:
                self.assertTrue(scene['motion']['acts'])
                self.assertIsNone(scene['guide'] if 'guide' in scene else None)


if __name__ == '__main__':
    unittest.main()
