import re
from collections import Counter
from .indexer import normalize,scan,digest


STOPWORDS = frozenset((
    "있는 하는 있다 했다 같다 오늘 정말 너무 그냥 때문 정도 부분 경우 것이다 생각 이야기 "
    "그리고 내가 나는 나의 대해 대한 것을 하는데 어떤 있다면 하지만 이건 그래서 하는지 "
    "the and for this with"
).split())


class Searcher:
    def __init__(self,s,e):
        self.s,self.db,self.e = s,s.db,e

    def neighbors(self,rel_path):
        p = normalize(self.s.c,rel_path)
        def paths(sql):
            return [r[0] for r in self.db.execute(sql,(p,))]
        return dict(
            outbound=paths('select distinct coalesce(dst_path,raw_target) from links where src_path=? order by 1'),
            inbound=paths('select distinct src_path from links where dst_path=? order by 1'),
            shared_sources=[dict(r) for r in self.db.execute("""
                select b.src_path as rel_path,count(distinct a.raw_target) as overlap
                from links a join links b on a.raw_target=b.raw_target
                where a.src_path=? and b.src_path<>a.src_path and b.src_path like 'wiki/%'
                and a.link_kind='source' and b.link_kind='source' and a.raw_target like 'mirror/%'
                group by b.src_path order by overlap desc,b.src_path""",(p,))])

    def status(self):
        c = self.s.c
        rows = self.db.execute('select * from files').fetchall()
        old = {r['rel_path']:r['sha256'] for r in rows}
        changes = {}
        for layer in ('wiki','mirror'):
            disk = scan(c,layer) if (c.vault/layer).exists() else set()
            known = {p for p in old if p.startswith(layer+'/')}
            changes[layer] = dict(new=len(disk-known),deleted=len(known-disk),
                modified=sum(digest((c.vault/p).read_bytes())!=old[p] for p in disk&known))
        meta = self.s.meta()
        meta.setdefault('embedding_model',c.embedding_model)
        return dict(**meta,layers=Counter(r['layer'] for r in rows),
            sections=Counter(r['layer']+'/'+r['section'] for r in rows),
            chunks=sum(r['chunk_count'] for r in rows),
            links=self.db.execute('select count(*) from links').fetchone()[0],
            pending=self.db.execute('select count(*) from pending').fetchone()[0],
            db_mb=round(sum(p.stat().st_size for p in [c.data/'meta.sqlite3',*(c.data/'chroma').rglob('*')] if p.is_file())/1048576,2),
            changes=changes)

    def keyword(self,q,filters,n):
        tokens = re.findall(r'[^\W_]+',q)[:32]
        if not tokens:
            return {}
        sql = 'select rel_path,content from chunks_fts where '
        args = []
        for key,val in filters.items():
            sql += key+' in ('+','.join('?'*len(val))+') and '
            args.extend(val)
        expr = ' OR '.join('"'+t+'"*' for t in tokens)
        rows = self.db.execute(sql+'chunks_fts match ? order by rank limit ?',[*args,expr,n]).fetchall()
        if not rows:
            like = ' or '.join('content like ?' for t in tokens)
            rows = self.db.execute(sql+'('+like+') limit ?',[*args,*['%'+t+'%' for t in tokens],n])
        result = {}
        for p,t in rows:
            result.setdefault(p,t)
        return result

    def vector(self,v,filters,n,exclude=(),need=0,batch=False):
        clauses = [{k:vals[0] if len(vals)==1 else {'$in':vals}} for k,vals in filters.items()]
        if exclude:
            clauses.append({'rel_path':{'$nin':sorted(exclude)}})
        where = {'$and':clauses} if len(clauses)>1 else clauses[0] if clauses else None
        col = self.s.collection
        count = col.count()
        result = {}
        while count:
            hits = col.query(query_embeddings=v if batch else [v],where=where,n_results=min(n,count),
                             include=['metadatas','documents','distances'])
            for group in zip(hits['metadatas'],hits['documents'],hits['distances']):
                for m,t,d in zip(*group):
                    path = m['rel_path']
                    if path not in result or result[path][1]<1-d:
                        result[path]=(t,1-d)
            if len(result)>=need or n>=count or len(hits['ids'][0])<n:
                break
            n *= 2
        return dict(sorted(result.items(),key=lambda item:-item[1][1]))

    def filters(self,layer,sections,exclude_ai,self_only=False):
        f = {}
        if layer!='all':
            f['layer']=[layer]
        if sections:
            f['section']=sections
        if exclude_ai:
            f['is_ai_generated']=[False]
        if self_only:
            f['is_self_evidence']=[True]
        return f

    def hit(self,p,text,signal,score,q=''):
        row = dict(self.db.execute('select * from files where rel_path=?',(p,)).fetchone())
        for k in ('sha256','mtime'):
            del row[k]
        for k in ('is_ai_generated','is_self_evidence'):
            row[k]=bool(row[k])
        text = ' '.join(text.split())
        start = max(0,text.lower().find(q.lower())-60)
        return dict(**row,signal=signal,score=score,snippet=text[start:start+240])

    def search(self,query,layer='all',sections=None,exclude_ai=False,self_only=False,
               mode='hybrid',top_k=8,with_links=False,exclude_meta=True):
        if exclude_meta and not sections:
            sections = [r[0] for r in self.db.execute("select distinct section from files where section!='meta'")]
            if not sections:
                return []
        f = self.filters(layer,sections,exclude_ai,self_only)
        n = max(24,top_k*4)
        vec,kw = {},{}
        if mode!='keyword':
            self.s.check()
            vec = self.vector(self.e.embed_query(query),f,n)
        if mode!='vector':
            kw = self.keyword(query,f,n)
        scores = Counter()
        for leg in (vec,kw):
            for i,p in enumerate(leg,1):
                scores[p]+=1/(60+i)
        results = []
        for p,score in scores.most_common(top_k):
            signal = 'both' if p in kw and p in vec else 'keyword' if p in kw else 'vector'
            r = self.hit(p,kw[p] if p in kw else vec[p][0],signal,score,query)
            if with_links:
                r['links']={k:v[:5] for k,v in self.neighbors(p).items() if k!='shared_sources'}
            results.append(r)
        return results

    def related(self,rel_path,target_layer='all',sections=None,unlinked_only=True,
                exclude_ai=False,exclude_meta=True,top_k=8):
        p = normalize(self.s.c,rel_path)
        vectors = self.s.collection.get(where={'rel_path':p},include=['embeddings'])['embeddings']
        if vectors is None or not len(vectors):
            raise ValueError('Not indexed: '+p)
        if len(vectors)>12:
            vectors = [vectors[i*(len(vectors)-1)//11] for i in range(12)]
        excluded = {p}
        if unlinked_only:
            links = self.neighbors(p)
            excluded.update(links['inbound']+links['outbound'])
        if exclude_meta:
            excluded.update(r[0] for r in self.db.execute("select rel_path from files where section='meta'"))
        f = self.filters(target_layer,sections,exclude_ai)
        n = max(80,top_k*4)
        vec = self.vector([list(map(float,v)) for v in vectors],f,n,excluded,top_k,batch=True)
        title,content = self.db.execute(
            "select title,group_concat(content,char(10)) from chunks_fts where rel_path=?",(p,)).fetchone()
        names = list(dict.fromkeys(re.findall(r'[^\W_]+',title.lower())))
        counts = Counter(t for t in re.findall(r'[^\W_]{2,}',content.lower()) if t not in STOPWORDS and t not in names)
        terms = [t for t,_ in counts.most_common(10)]
        titles = self.related_keywords(names,f,excluded,n)
        keywords = self.related_keywords(terms,f,excluded,n)
        scores = Counter()
        for leg,weight in ((vec,1.0),(titles,0.8),(keywords,0.5)):
            for i,path in enumerate(leg,1):
                scores[path]+=weight/(12+i)
        results = []
        for path,score in scores.most_common(top_k):
            kw = titles.get(path) or keywords.get(path)
            signal = 'keyword' if path not in vec else 'both' if kw else 'vector'
            hit = self.hit(path,kw or vec[path][0],signal,score)
            hit['cosine'] = vec[path][1] if path in vec else None
            results.append(hit)
        return results

    def related_keywords(self,tokens,filters,excluded,n):
        if not tokens:
            return {}
        clauses = ['chunks_fts match ?']
        args = [' OR '.join('"'+t+'"*' for t in tokens)]
        for key,values in filters.items():
            clauses.append(key+' in ('+','.join('?'*len(values))+')')
            args.extend(values)
        clauses.append('rel_path not in ('+','.join('?'*len(excluded))+')')
        args.extend(sorted(excluded))
        sql = ('select rel_path,content from chunks_fts where '+' and '.join(clauses)
               +' order by bm25(chunks_fts,0,0,0,0,0,0,5,1),rel_path limit ?')
        result = {}
        for path,text in self.db.execute(sql,[*args,n]):
            result.setdefault(path,text)
        return result
