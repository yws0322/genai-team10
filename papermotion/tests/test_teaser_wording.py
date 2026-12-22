import unittest

from backend import contributions, media, reason, wording

ABSTRACT=('Abstract\nEditing images is useful in practice. In this work, we propose GridFlow, a novel planner for sparse grids that '
          'needs no retraining. GridFlow reduces planning time by 84% on the MAZE benchmark while keeping the success rate of the original planner. '
          'GridFlow supports reverse planning by simply reading the same path backwards.')


def paper(*pages,title='GridFlow: Planning on Sparse Grids'):
    return {'title':title,'abstract':'','authors':'Ann Lee∗; Bo Kim','figures':[
                dict(id='f2-1',label='Figure 1',page=2,caption='Figure 1: Overview of the planner on a sparse grid. Best viewed in color.'),
                dict(id='f3-1',label='Figure 2',page=3,caption='Figure 2: Planning time on the MAZE benchmark.')],
            'pages':[{'number':i,'text':text} for i,text in enumerate(pages,1)]}


class TeaserWordingTests(unittest.TestCase):
    def test_remark_in_a_later_section_does_not_replace_the_main_claims(self):
        p=paper(ABSTRACT,'1\nIntroduction\nPlanning is slow. GridFlow is fast. GridFlow is simple.',
                '3\nMethod\nOne of the most important contributions of this work is showing that a small term at the end of the path is enough.')
        self.assertEqual([],contributions.explicit(p))

    def test_abstract_continues_on_the_next_page(self):
        cut=ABSTRACT[:ABSTRACT.index(' by simply')]
        spans,_=contributions.front_matter(paper(cut,'by simply reading the same path backwards.\n\n1\nIntroduction\nPlanning is slow.'))
        self.assertEqual([1,2],[number for number,_ in spans])

    def test_scene_text_is_complete_marked_and_from_the_paper(self):
        p=paper(ABSTRACT,'1\nIntroduction\nGridFlow is the first planner that runs on a phone. GridFlow works.')
        name=contributions.method_name(p)
        self.assertEqual('GridFlow',name)
        abstract,_=contributions.front_matter(p)
        items=[dict(title=wording.headline(c['quote']),description=c['quote'],category=c['category'],evidence=c)
               for c in contributions.claims(abstract,name,True)]
        self.assertEqual(3,len(items))
        scenes=wording.compose(p,items,['f2-1','f3-1',None],reason.claim_terms)
        self.assertEqual('GridFlow',scenes[0]['title'])
        self.assertIn('planner for sparse grids',scenes[0]['subtitle'].lower())
        self.assertIn('**84%**',scenes[1]['takeaway'])
        self.assertTrue(scenes[0]['statement'].startswith('**GridFlow**'))
        source=' '.join(page['text'] for page in p['pages']).lower()
        for scene in scenes:
            self.assertTrue(scene['takeaway'])
            self.assertIn(wording.plain(scene['takeaway']).lower()[-25:],source)

    def test_shortening_never_leaves_a_dangling_phrase(self):
        text='Our planner reduces the need for many heavily engineered task-specific components, improving robustness across several unseen maps'
        for limit in range(30,120,5):
            short=wording.shorten(text,limit)
            self.assertFalse(wording.HUNGRY.search(short) if short else None,short)
        self.assertEqual('',wording.shorten('Training models on such a representation',20))

    def test_words_broken_by_the_layout_are_restored(self):
        repair=wording.hyphens(paper('A text-to-image model. The text\nis an image to-image. We use text-\nto-image and represen-\ntation. A representation.'))
        self.assertEqual('text-to-image',repair('textto-image'))
        self.assertEqual('representation',repair('represen- tation'))

    def test_numbers_must_exist_in_the_paper(self):
        p=paper(ABSTRACT)
        self.assertTrue(wording.grounded(p,'Planning time falls by **84%**'))
        self.assertFalse(wording.grounded(p,'Planning time falls by **85%**'))

    def test_black_cards_leave_time_for_every_figure(self):
        self.assertEqual(0,media.statement_cards(5,30))
        self.assertEqual(2,media.statement_cards(4,60))


if __name__=='__main__':
    unittest.main()
