"""Re-embed only files whose parsed chunks differ from what is stored (after parser rule changes)."""
import collections, json, os, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.chdir(ROOT)
from wiki_search.config import load
from wiki_search.parser import parse, eligible
from wiki_search.locking import locked
from wiki_search.store import Store
from wiki_search.embedder import FastEmbedProvider
from wiki_search.indexer import index

c = load()
v = c.vault
db = sqlite3.connect(c.data / "meta.sqlite3")
old = collections.defaultdict(dict)
for p, i, t in db.execute("select rel_path,chunk_index,content from chunks_fts"):
    old[p][int(i)] = t
db.close()
changed = []
for f in v.rglob("*.md"):
    rel = f.relative_to(v).as_posix()
    if not eligible(rel):
        continue
    ch = parse(rel, f.read_text(encoding="utf-8"), c)[1]
    if [old[rel][i] for i in sorted(old.get(rel, {}))] != ch:
        changed.append(rel)
print("changed", len(changed), dict(collections.Counter(r.split("/")[1] for r in changed)), flush=True)
dry = "--dry" in sys.argv
if changed and not dry:
    with locked(c.data, timeout=600.0), Store.opened(c) as s:
        print(json.dumps(index(s, FastEmbedProvider(c), paths=changed, force=True), ensure_ascii=False), flush=True)
