import hashlib
from datetime import datetime, timezone
from .parser import eligible,parse


def normalize(c,path):
    p = (c.vault/path).resolve().relative_to(c.vault).as_posix()
    if not eligible(p):
        raise ValueError('Invalid markdown path: '+p)
    return p


def scan(c,layer):
    result = set()
    for name in (['wiki','mirror'] if layer=='all' else [layer]):
        root = c.vault/name
        if not root.is_dir():
            raise ValueError('Missing layer: '+name)
        for folder,dirs,files in root.walk(on_error=raise_error):
            dirs[:] = [d for d in dirs if d!='.obsidian']
            for f in files:
                p = folder/f
                if eligible(p.relative_to(c.vault).as_posix()) and not p.is_symlink():
                    result.add(normalize(c,p))
    return result


def raise_error(error):
    raise error


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def index(s,e,layer='all',paths=None,deleted=None,rebuild=False,force=False):
    c,db = s.c,s.db
    targeted = bool(paths or deleted)
    if rebuild and targeted:
        raise ValueError('Rebuild requires a scan')
    if not rebuild:
        s.check()
    jobs = {normalize(c,p) for p in paths or []} if targeted else scan(c,layer)
    remove = {normalize(c,p) for p in deleted or []}
    old = dict(db.execute('select rel_path,sha256 from files').fetchall())
    pending = {r[0] for r in db.execute('select path from pending')}
    if rebuild:
        if layer!='all' and any(not p.startswith(layer+'/') for p in old.keys()|pending):
            raise ValueError('Use index --rebuild --layer all to preserve other layers')
        with db:
            for table in ('files','links','chunks_fts','meta','pending'):
                db.execute('delete from '+table)
        if 'vault_chunks' in [getattr(x,'name',x) for x in s.client.list_collections()]:
            s.client.delete_collection('vault_chunks')
        s.__dict__.pop('collection',None)
        old,pending = {},set()
    if not targeted:
        remove |= {p for p in old if layer=='all' or p.startswith(layer+'/')} - jobs
    jobs |= {p for p in pending if layer=='all' or p.startswith(layer+'/')}
    with db:
        db.executemany('replace into meta values(?,?)',[('schema_version','3'),('embedding_model',c.embedding_model)])
    stats = dict(indexed=0,deleted=0,skipped=0,chunks=0)
    batch = []

    def flush():
        if not batch:
            return
        with db:
            db.executemany('replace into pending values(?)',[(p,) for p,_ in batch])
        stale = [p for p,_ in batch if p in old or p in pending]
        if stale:
            s.collection.delete(where={'rel_path':{'$in':stale}})
        rows = [(f'{p}#c{i}',t,doc[0]) for p,doc in batch if doc for i,t in enumerate(doc[1])]
        for i in range(0,len(rows),c.batch_size):
            ids,texts,meta = map(list,zip(*rows[i:i+c.batch_size]))
            s.collection.upsert(ids=ids,documents=texts,metadatas=meta,embeddings=e.embed_passages(texts))
        with db:
            for p,doc in batch:
                if p in old:
                    s.remove(p)
                if doc:
                    s.put(*doc)
                    stats['indexed']+=1
                elif p in old:
                    stats['deleted']+=1
                db.execute('delete from pending where path=?',(p,))
            s.resolve()
            db.execute("replace into meta values('last_indexed_at',?)",(datetime.now(timezone.utc).isoformat(),))
        stats['chunks']+=len(rows)
        batch.clear()

    for p in sorted(jobs|remove):
        doc = None
        file = c.vault/p
        if p not in remove and file.is_file():
            raw = file.read_bytes()
            sha = digest(raw)
            if not force and p not in pending and old.get(p)==sha:
                stats['skipped']+=1
                continue
            doc = (*parse(p,raw.decode('utf8','replace'),c),sha,file.stat().st_mtime)
        batch.append((p,doc))
        if len(batch)>=c.checkpoint:
            flush()
    flush()
    return stats
