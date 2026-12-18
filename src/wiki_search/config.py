import os
from pathlib import Path
from dataclasses import dataclass
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Config:
    vault: Path
    data: Path
    embedding_model: str = "intfloat/multilingual-e5-small"
    batch_size: int = 16
    threads: int = 2
    limit: int = 1200
    overlap: int = 150
    checkpoint: int = 50


def load():
    env = {**dotenv_values(ROOT/'.env'), **dotenv_values(ROOT/'.env.local'), **os.environ}
    if not env.get('OBSIDIAN_VAULT'):
        raise ValueError('OBSIDIAN_VAULT required')
    c = Config(Path(env['OBSIDIAN_VAULT']).resolve(),
               (ROOT / env.get('WIKI_SEARCH_DATA_DIR','data')).resolve(),
               env.get('EMBEDDING_MODEL', Config.embedding_model),
               *[int(env.get(k,d)) for k,d in zip(
                   'EMBEDDING_BATCH_SIZE EMBEDDING_THREADS CHUNK_MAX_CHARS CHUNK_OVERLAP_CHARS INDEX_CHECKPOINT_BATCH'.split(),
                   (16,2,1200,150,50))])
    if not c.vault.is_dir() or c.data.is_relative_to(c.vault):
        raise ValueError('Invalid vault or data directory')
    if min(c.batch_size,c.threads,c.checkpoint)<1 or not 0<=c.overlap<c.limit:
        raise ValueError('Invalid size or overlap')
    return c
