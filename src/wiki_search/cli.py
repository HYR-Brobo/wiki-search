import argparse
import sys
import json
from .config import load
from .locking import locked
from .store import Store
from .embedder import FastEmbedProvider
from .indexer import index


def arguments():
    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest='command',required=True)
    for name in ('index','search','related','neighbors','status'):
        p = subs.add_parser(name)
        p.add_argument('--json',action='store_true')
        if name in ('index','search','related'):
            p.add_argument('--target-layer' if name=='related' else '--layer',
                           default='all',choices=['all','wiki','mirror'])
        if name in ('neighbors','related'):
            p.add_argument('rel_path')
        if name in ('search','related'):
            p.add_argument('--section',dest='sections',nargs='+')
            p.add_argument('--top-k',type=int,default=8)
            p.add_argument('--exclude-ai',action='store_true')
        if name=='index':
            for k in ('paths','deleted'):
                p.add_argument('--'+k,nargs='+')
            for k in ('force','rebuild'):
                p.add_argument('--'+k,action='store_true')
        if name=='search':
            p.add_argument('query')
            p.add_argument('--include-meta',dest='exclude_meta',action='store_false')
            p.add_argument('--mode',choices=['hybrid','vector','keyword'],default='hybrid')
            p.add_argument('--self-only',action='store_true')
            p.add_argument('--with-links',action='store_true')
        if name=='related':
            p.add_argument('--include-linked',dest='unlinked_only',action='store_false')
    return parser


def main():
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    opts = vars(arguments().parse_args())
    cmd = opts.pop('command')
    as_json = opts.pop('json')
    try:
        c = load()
        with locked(c.data, timeout=30.0), Store.opened(c) as s:
            e = FastEmbedProvider(c)
            if cmd=='index':
                result = index(s,e,**opts)
            else:
                from .searcher import Searcher
                result = getattr(Searcher(s,e),cmd)(**opts)
        if as_json:
            print(json.dumps(result,ensure_ascii=False))
        elif isinstance(result,list):
            for r in result:
                print(r['rel_path'],r['signal'],round(r['score'],5),r['snippet'])
                if 'links' in r:
                    print(r['links'])
        else:
            for k,v in result.items():
                print(k,json.dumps(v,ensure_ascii=False))
        return 0
    except Exception as error:
        print(str(error),file=sys.stderr)
        return 1
