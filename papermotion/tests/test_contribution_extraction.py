import unittest
from pathlib import Path

import pymupdf

from backend.reason import extractive
from backend.main import replace_suggestions, select_contribution_drafts
from backend.schema import Contribution, ContributionDraft, Evidence, Scene


SAMPLE = Path(__file__).resolve().parents[1] / 'storage/samples/ddim.pdf'


class ContributionExtractionTests(unittest.TestCase):
    def test_sample_keeps_central_claims_and_skips_figure_observations(self):
        with pymupdf.open(SAMPLE) as pdf:
            pages = [{'number': i + 1, 'text': page.get_text()} for i, page in enumerate(pdf)]
            abstract = pages[0]['text'].split('ABSTRACT', 1)[1].split('INTRODUCTION', 1)[0]
        project = {'paper': {'pages': pages, 'abstract': abstract, 'figures': [],
                             'sections': [{'title': '2 BACKGROUND', 'page': 2}]},
                   'contributions': []}
        found = extractive(project, SAMPLE)
        text = ' '.join(item['description'] for item in found).lower()
        self.assertEqual(3, len(found))
        self.assertIn('denoising diffusion implicit models', text)
        self.assertIn('same training objective', text)
        self.assertIn('faster', text)
        self.assertNotIn('we show cifar10 and celeba samples', text)
        project['contributions'] = found
        self.assertEqual([], extractive(project, SAMPLE, more=True))

    def test_show_that_figure_caption_is_not_a_contribution(self):
        sentence = ('We show that Figure 2 displays several samples from the benchmark '
                    'with the same number of training steps.')
        project = {'paper': {'pages': [{'number': 1, 'text': sentence}], 'abstract': sentence,
                             'figures': [], 'sections': []}, 'contributions': []}
        self.assertEqual([], extractive(project, SAMPLE))

    def test_model_draft_needs_a_matching_central_anchor(self):
        with pymupdf.open(SAMPLE) as pdf:
            pages = [{'number': i + 1, 'text': page.get_text()} for i, page in enumerate(pdf)]
            abstract = pages[0]['text'].split('ABSTRACT', 1)[1].split('INTRODUCTION', 1)[0]
        project = {'paper': {'pages': pages, 'abstract': abstract, 'figures': [],
                             'sections': [{'title': '2 BACKGROUND', 'page': 2}]},
                   'contributions': []}
        method = extractive(project, SAMPLE)[0]['evidence']['quote']
        figure = ('we show CIFAR10 and CelebA samples with the same number '
                  'of sampling steps and varying σ.')
        drafts = [
            ContributionDraft(title='DDIM method', description=method, source='author-stated',
                              category='method', visualization='', page=1, quote=method,
                              anchor_page=1, anchor_quote=method, figures=[]),
            ContributionDraft(title='Displayed samples', description=figure, source='author-stated',
                              category='finding', visualization='', page=7, quote=figure,
                              anchor_page=1, anchor_quote=method, figures=[]),
        ]
        selected = select_contribution_drafts(project, SAMPLE, drafts)
        self.assertEqual(['DDIM method'], [item['title'] for item in selected])

    def test_reextract_keeps_human_work_and_removes_stale_clips(self):
        def contribution(char, quote, source='extractive', approved=False):
            return Contribution(id=char * 32, title=quote, description=quote, source=source,
                                evidence=Evidence(page=1, quote=quote, verified=True),
                                approved=approved).model_dump()
        old = [contribution('a', 'Existing method claim'),
               contribution('b', 'Weak incidental observation'),
               contribution('c', 'Manual contribution', source='user-added'),
               contribution('d', 'Approved result', approved=True)]
        scenes = [Scene(id=char * 32, title='Clip', duration=5,
                        contribution_ids=[char * 32]).model_dump() for char in 'ab']
        project = {'paper': {'figures': []}, 'contributions': old, 'scenes': scenes,
                   'versions': {}, 'export': {'video': 'old'}, 'social': None, 'consistency': []}
        updated = contribution('e', 'Existing method claim')
        replace_suggestions(project, [updated])
        self.assertEqual({'a' * 32, 'c' * 32, 'd' * 32},
                         {item['id'] for item in project['contributions']})
        self.assertEqual(['a' * 32], [scene['id'] for scene in project['scenes']])
        self.assertIsNone(project['export'])


if __name__ == '__main__':
    unittest.main()
