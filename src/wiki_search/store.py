import os
from contextlib import contextmanager, chdir
import sqlite3
from pathlib import PurePosixPath
from functools import cached_property


class Store:
    def __init__(self,c):
        self.c = c
        c.data.mkdir(parents=True,exist_ok=True)
        self.db = sqlite3.connect(c.data/'meta.sqlite3')
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS meta(key PRIMARY KEY,value);
        CREATE TABLE IF NOT EXISTS files(rel_path PRIMARY KEY,layer,section,title,sha256,mtime,
            chunk_count,doc_type,focus,category,note_status,status,date,page_id,is_ai_generated,is_self_evidence);
        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
            rel_path UNINDEXED,chunk_index UNINDEXED,layer UNINDEXED,section UNINDEXED,
            is_ai_generated UNINDEXED,is_self_evidence UNINDEXED,title,content,tokenize='unicode61');
        CREATE TABLE IF NOT EXISTS links(src_path,raw_target,dst_path,link_kind);
        CREATE INDEX IF NOT EXISTS src ON links(src_path);
        CREATE INDEX IF NOT EXISTS dst ON links(dst_path);
        CREATE TABLE IF NOT EXISTS pending(path PRIMARY KEY);
        """)

    @classmethod
    @contextmanager
    def opened(cls,c):
        """Keep the ASCII HNSW path valid through reads, writes and persistence."""
        c.data.mkdir(parents=True,exist_ok=True)
        with chdir(c.data):
            store = cls(c)
            try:
                yield store
            finally:
                store.db.close()

    @cached_property
    def client(self):
        os.environ['ANONYMIZED_TELEMETRY']='False'
        import chromadb
        path = self.c.data/'chroma'
        # Windows HNSW cannot serialize to some non-ASCII absolute paths.
        if os.name=='nt' and not str(path).isascii():
            if path.parent == path.cwd():
                path = path.name
            elif path.drive == path.cwd().drive and os.path.relpath(path).isascii():
                path = os.path.relpath(path)
            else:
                raise ValueError('Use with Store.opened(config) for Unicode Windows data paths')
        return chromadb.PersistentClient(path=str(path))

    @cached_property
    def collection(self):
        return self.client.get_or_create_collection('vault_chunks',embedding_function=None,
                                                   metadata={'hnsw:space':'cosine'})

    def meta(self):
        return dict(self.db.execute('select * from meta').fetchall())

    def check(self):
        if self.meta().get('schema_version','3')!='3':
            raise ValueError('Chunk format changed. Run index --rebuild')
        if self.meta().get('embedding_model',self.c.embedding_model)!=self.c.embedding_model:
            raise ValueError('Embedding model changed. Run index --rebuild')

    def remove(self,path):
        for table,key in [('files','rel_path'),('chunks_fts','rel_path'),('links','src_path')]:
            self.db.execute(f'delete from {table} where {key}=?',(path,))

    def put(self,m,chunks,links,sha,mtime):
        path = m['rel_path']
        data = dict(m,sha256=sha,mtime=mtime,chunk_count=len(chunks))
        self.db.execute(f"insert into files ({','.join(data)}) values ({','.join('?'*len(data))})",tuple(data.values()))
        self.db.executemany('insert into chunks_fts values(?,?,?,?,?,?,?,?)',
            [(path,i,m['layer'],m['section'],m['is_ai_generated'],m['is_self_evidence'],m['title'],t)
             for i,t in enumerate(chunks)])
        self.db.executemany('insert into links values(?,?,NULL,?)',[(path,t,k) for t,k in links])

    def resolve(self):
        paths = {r[0] for r in self.db.execute('select rel_path from files')}
        names = {}
        for p in paths:
            name = PurePosixPath(p).name
            names[name] = None if name in names else p
        def lookup(t):
            t = t if t.lower().endswith('.md') else t+'.md'
            return next((p for p in ('wiki/'+t,t,'mirror/'+t) if p in paths),
                        names.get(PurePosixPath(t).name) if not t.startswith(('wiki/','mirror/')) else None)
        updates = [(lookup(t),i) for i,t in self.db.execute('select rowid,raw_target from links')]
        self.db.executemany('update links set dst_path=? where rowid=?',updates)
