import unittest,sys
sys.path.insert(0,'src')
from wiki_search.cli import arguments


class CLI(unittest.TestCase):
    def test_flags(self):
        a=arguments().parse_args('search word --exclude-ai --self-only --json'.split())
        self.assertTrue(a.exclude_meta)
        self.assertFalse(arguments().parse_args('search word --include-meta'.split()).exclude_meta)
        self.assertTrue(a.json and a.exclude_ai and a.self_only)
        self.assertFalse(arguments().parse_args('related page --include-linked'.split()).unlinked_only)
