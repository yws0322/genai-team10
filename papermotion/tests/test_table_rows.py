import tempfile
import unittest
from pathlib import Path
import shutil

import pymupdf as fitz

from backend import figures, paper


class TableRows(unittest.TestCase):
    def test_chain_above_and_below(self):
        page=fitz.open().new_page()
        caption=fitz.Rect(20,100,220,115)
        for first,direction in [(120,1),(82,-1)]:
            rows=[(30,y,210,y+12) for y in (first+direction*i*16 for i in range(5))]
            more=[(30,215,210,225),(35,196,210,208),(30,1,210,8)]
            box=paper.table_region(page,caption,more+rows[::-1])
            for row in rows:
                self.assertTrue(box.contains(fitz.Rect(row)))
            for row in more:
                self.assertFalse(box.contains(fitz.Rect(row)))

    def test_ddim_error_row_restored_even_with_cached_header(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            source=folder/'paper.pdf'
            shutil.copy(Path(__file__).resolve().parents[1]/'storage/samples/ddim.pdf',source)
            table=dict(id='f9-1',label='Table 2',page=9,asset='figure-9-1.png',
                       box=[135.566,75.815,476.434,124.731])
            old=folder/figures.asset_name(table['id'])
            old.write_text('null')
            paper.refresh_table_assets(dict(figures=[table]),source,folder)
            self.assertNotEqual(old.name,figures.asset_name(table['id'],table['asset']))
            art=figures.load(folder,table)
            text=' '.join(p['text'] for p in art['parts'])
            self.assertIn('S 10 20 50 100 200 500 1000',text)
            self.assertIn('Error 0.014 0.0065 0.0023 0.0009 0.0004 0.0001 0.0001',text)
