import json
import os
import tempfile
import unittest
from pathlib import Path

import pymupdf

from backend import contributions, figures, wording
from backend.schema import FigureMotion

CAPTION='Figure 1: Overview of the approach.'


def paper(*pages):
    return {'title': 'A Study', 'abstract': '', 'figures': [],
            'pages': [{'number': i, 'text': text} for i, text in enumerate(pages, 1)]}


class ExplicitContributionTests(unittest.TestCase):
    def quotes(self, *pages):
        return [c['quote'] for c in contributions.explicit(paper(*pages))]

    def test_bulleted_list_wins_over_other_claims(self):
        text=('Abstract\nWe propose something broad that improves results over prior work in many settings.\n\n'
              '1\nIntroduction\nOur main contributions are as follows:\n\n'
              '• We introduce a routing layer that selects experts per token.\n\n'
              '• We prove a tight bound on the regret of the router.\n\n'
              '• We release a benchmark with ten thousand annotated queries.\n\n'
              '2\nRelated Work\nIn contrast, we propose combining routers with caches to save memory.')
        self.assertEqual(['We introduce a routing layer that selects experts per token.',
                          'We prove a tight bound on the regret of the router.',
                          'We release a benchmark with ten thousand annotated queries.'], self.quotes(text))

    def test_inline_numbering_and_page_break(self):
        inline=('1 Introduction\nThe contributions of this paper are: (1) a sampler that needs no retraining, '
                '(2) an analysis of its convergence, and (3) a large scale evaluation on speech.\n')
        self.assertEqual(3, len(self.quotes(inline)))
        first='1 Introduction\nWe make the following contributions:\n• We design a planner for sparse rewards.\n3'
        second='• We show that the planner transfers to unseen robots.\n2 Method\nWe present details here.'
        self.assertEqual(2, len(self.quotes(first, second)))

    def test_author_contributions_are_not_claims(self):
        text='Author contributions: (1) Ann wrote the code for training, (2) Bob wrote the evaluation suite.'
        self.assertEqual([], self.quotes(text))

    def test_related_work_is_never_a_source(self):
        text=('Abstract\nWe thus propose Anchor Search (AS): a method that finds stable anchors in noisy graphs.\n\n'
              '1\nIntroduction\nGraphs are noisy and large in practice.\n\n2\nRelated Works\n'
              'In contrast, we propose combining anchors with coarse labels to identify good nodes.')
        abstract,introduction=contributions.front_matter(paper(text))
        found=list(contributions.claims(abstract+introduction,'AS'))
        self.assertEqual(1, len(found))
        self.assertEqual('Anchor Search (AS): method that finds stable anchors in noisy graphs', wording.headline(found[0]['quote']))


class FigureDecompositionTests(unittest.TestCase):
    def build(self, draw):
        folder=Path(self.temp.name)
        doc=pymupdf.open()
        page=doc.new_page(width=400,height=500)
        draw(page)
        page.insert_text((60,262),CAPTION,fontsize=9)
        for i in range(6):
            page.insert_text((40,300+i*12),'This is ordinary running text of the paper that is not a figure.',fontsize=10)
        doc.save(folder/'paper.pdf')
        return folder,{'id':'f1-1','label':'Figure 1','page':1,'caption':CAPTION,'box':[40,60,360,270]}

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def test_vector_figure_becomes_ordered_moving_pieces(self):
        def draw(page):
            for x,name in ((60,'Encoder'),(260,'Decoder')):
                page.draw_rect(pymupdf.Rect(x,120,x+80,180),color=(0,0,1),fill=(.8,.9,1))
                page.insert_text((x+18,153),name,fontsize=11,fontname='cour')
            page.draw_line((145,150),(250,150))
            page.draw_polyline([(250,146),(258,150),(250,154)],fill=(0,0,0),closePath=True)
        folder,figure=self.build(draw)
        art=figures.load(folder,figure)
        self.assertEqual({'Encoder','Decoder'},{e['t'] for e in art['elements'] if e['k']=='text'})
        self.assertTrue(any(e.get('arrow') for e in art['elements']))
        part={e['t']:e['p'] for e in art['elements'] if e['k']=='text'}
        self.assertLess(part['Encoder'],part['Decoder'])
        # No picture of the figure is stored, and the result is reused.
        self.assertFalse(any(e['k']=='image' for e in art['elements']))
        self.assertEqual(art,json.loads((folder/figures.asset_name('f1-1')).read_text()))

    def test_bars_grow_from_their_baseline(self):
        def draw(page):
            for i,height in enumerate((30,60,90,45,75)):
                page.draw_rect(pymupdf.Rect(80+i*40,220-height,100+i*40,220),color=None,fill=(.2,.4,.8))
        folder,figure=self.build(draw)
        bars=[e for e in figures.load(folder,figure)['elements'] if e['k']=='bar']
        self.assertEqual(5,len(bars))
        self.assertEqual({'up'},{e['dir'] for e in bars})

    def test_flat_bitmap_is_divided_into_panels(self):
        sheet=pymupdf.open()
        canvas=sheet.new_page(width=600,height=300)
        for x in (30,240,450):
            canvas.draw_rect(pymupdf.Rect(x,60,x+120,240),color=(0,0,0),fill=(.7,.85,.7))
        png=canvas.get_pixmap().tobytes('png')
        folder,figure=self.build(lambda page:page.insert_image(pymupdf.Rect(60,80,340,220),stream=png))
        pieces=[e for e in figures.load(folder,figure)['elements'] if e['k']=='image']
        self.assertGreaterEqual(len(pieces),3)

    def test_prose_is_not_a_figure(self):
        folder,figure=self.build(lambda page:page.insert_text((60,150),'Only words here',fontsize=11))
        self.assertIsNone(figures.load(folder,figure))

    def test_direction_uses_each_part_once(self):
        with self.assertRaises(ValueError):
            FigureMotion(acts=[{'parts':[0,1]},{'parts':[1]}])


if __name__ == '__main__':
    unittest.main()
