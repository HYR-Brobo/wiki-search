import unittest,sys,tempfile
from pathlib import Path
sys.path.insert(0,'src')
from wiki_search.config import Config
from wiki_search.store import Store
from wiki_search.indexer import index
from wiki_search.searcher import Searcher


class Fake:
    model_name='fake'
    calls=0
    def embed_query(self,t):
        self.calls+=1
        return [1.,float('alpha' in t)]
    def embed_passages(self,ts):
        return [self.embed_query(t) for t in ts]


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Path('.tmp_tests').mkdir(exist_ok=True)
        root=Path(tempfile.mkdtemp(dir='.tmp_tests')).resolve()
        cls.c=Config(root/'vault',root/'data','fake',checkpoint=2)
        cls.s=Store(cls.c)
        cls.e=Fake()
        cls.q=Searcher(cls.s,cls.e)
        for p,t in {
            'wiki/self/a.md':'---\nsources: [mirror/diary/x.md]\n---\nalpha [[b]] 복합검색어',
            'wiki/self/b.md':'---\nsources: [mirror/diary/x.md]\n---\nalpha',
            'wiki/self/c.md':'[[self/a]]',
            'wiki/self/d.md':'alpha',
            'wiki/index.md':'alpha',
            'mirror/notes/y.md':'---\ncategory: AI 생성\n---\nalpha',
            'mirror/notes/z.md':'---\ncategory: "AI생성"\n---\nalpha',
            'mirror/diary/x.md':'alpha'}.items():
            file=cls.c.vault/p
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text(t,encoding='utf8')
        index(cls.s,cls.e)

    def test_search(self):
        hits=self.q.search('alpha',exclude_ai=True,with_links=True)
        self.assertEqual(hits[0]['signal'],'both')
        self.assertGreater(hits[0]['score'],1/61)
        self.assertFalse(any(h['is_ai_generated'] for h in hits))
        self.assertEqual([h['section'] for h in self.q.search('alpha',self_only=True)],['diary'])
        self.assertEqual(self.q.search('검색" (*!',mode='keyword')[0]['rel_path'],'wiki/self/a.md')

    def test_graph(self):
        before=self.e.calls
        p='wiki/self/a.md'
        g=self.q.neighbors(p)
        self.assertIn('wiki/self/b.md',g['outbound'])
        self.assertEqual(g['inbound'],['wiki/self/c.md'])
        self.assertEqual(g['shared_sources'],[dict(rel_path='wiki/self/b.md',overlap=1)])
        self.assertEqual([r['rel_path'] for r in self.q.related(p,'wiki')],['wiki/self/d.md'])
        self.assertEqual(self.e.calls,before)

    def test_delta(self):
        def run(**kw):
            return index(self.s,self.e,**kw)
        self.assertEqual(run()['skipped'],8)
        p=self.c.vault/'wiki/self/new.md'
        for word in ('first','second'):
            p.write_text(word)
            self.assertEqual(run(paths=[p])['indexed'],1)
        self.assertFalse(self.q.search('first',mode='keyword'))
        self.assertEqual(run(deleted=['wiki/self/new.md'])['deleted'],1)
        run(paths=[p])
        p.unlink()
        self.assertEqual(run(paths=[p])['deleted'],1)
        self.c.embedding_model='changed'
        try:
            with self.assertRaisesRegex(ValueError,'rebuild'):
                run()
        finally:
            self.c.embedding_model='fake'

    def test_meta(self):
        for mode in ('keyword','vector','hybrid'):
            self.assertNotIn('meta',[h['section'] for h in self.q.search('alpha',mode=mode)])
            self.assertIn('meta',[h['section'] for h in self.q.search('alpha',mode=mode,exclude_meta=False)])
            self.assertEqual(self.q.search('alpha',sections=['meta'],mode=mode)[0]['section'],'meta')

    def test_batch(self):
        from unittest.mock import Mock
        store=Mock(c=self.c,db=self.s.db)
        store.collection.get.return_value={'embeddings':[[1.,0.],[0.,1.]]}
        store.collection.count.return_value=2
        x,y={'rel_path':'wiki/self/d.md'},{'rel_path':'wiki/self/b.md'}
        store.collection.query.return_value=dict(metadatas=[[x,y],[y,x]],documents=[['x','y'],['y','x']],
            distances=[[.1,.5],[.01,.4]],ids=[[1,2],[2,1]])
        before=self.e.calls
        hits=Searcher(store,self.e).related('wiki/self/a.md','wiki',unlinked_only=False)
        self.assertEqual(len(store.collection.query.call_args.kwargs['query_embeddings']),2)
        self.assertEqual((hits[0]['signal'],hits[0]['cosine']),('both',.99))
        self.assertEqual(before,self.e.calls)

    def test_external_cwd(self):
        import subprocess
        root=self.c.data.parent/'한글'
        cfg=Config(root/'vault',root/'data','fake')
        for name,body in [('wiki/self/alpha.md','topic'),('mirror/diary/y.md','topic'),('mirror/diary/z.md','alpha topic')]:
            file=cfg.vault/name
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text(body)
        code="""import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from wiki_search.config import Config
from wiki_search.store import Store
from wiki_search.searcher import Searcher
from wiki_search.indexer import index
from unittest.mock import Mock
c=Config(Path(sys.argv[2]),Path(sys.argv[3]),'fake')
cwd=Path.cwd()
with Store.opened(c) as s:
    e=Mock()
    e.embed_passages.side_effect=lambda texts:[[1.,0.] for t in texts]
    e.embed_query.return_value=[1.,0.]
    assert index(s,e)['indexed']==3
    q=Searcher(s,e)
    assert q.search('alpha')
    e.reset_mock()
    assert q.related('wiki/self/alpha.md','mirror')[0]['rel_path']=='mirror/diary/z.md'
    assert not e.mock_calls
assert Path.cwd()==cwd
"""
        subprocess.run([sys.executable,'-c',code,str(Path('src').resolve()),str(cfg.vault),str(cfg.data)],
                       cwd=Path.cwd().anchor,check=True)

    def test_schema(self):
        self.assertEqual(self.s.meta()['schema_version'],'3')
        try:
            self.s.db.execute("replace into meta values('schema_version','2')")
            with self.assertRaisesRegex(ValueError,r'Chunk format changed\. Run index --rebuild'):
                self.s.check()
        finally:
            self.s.db.rollback()


class Lock(unittest.TestCase):
    def test_contention(self):
        import threading
        from wiki_search.locking import locked
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            ready = threading.Event()
            release = threading.Event()
            def hold():
                with locked(data):
                    ready.set()
                    release.wait(5)
            thread = threading.Thread(target=hold)
            thread.start()
            try:
                self.assertTrue(ready.wait(2))
                with self.assertRaisesRegex(TimeoutError,'Index lock busy'):
                    with locked(data, timeout=0):
                        pass
                threading.Timer(0.1, release.set).start()
                with locked(data, timeout=2, poll=0.02):
                    self.assertTrue(release.is_set())
            finally:
                release.set()
                thread.join()
