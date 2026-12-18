import unittest,sys
from pathlib import Path
sys.path.insert(0,'src')
from wiki_search.config import Config
from wiki_search.parser import parse
from wiki_search.embedder import FastEmbedProvider
from unittest.mock import Mock

c = Config(Path(),Path(),limit=70,overlap=8)


class Parser(unittest.TestCase):
    def test_clean(self):
        m,ch,l = parse('mirror/notes/x.md','''---
title: Sample
sources: [mirror/notes/b.md, "https://example.org"]
notion_page_id: aa-bb
note_status: 스택 노트
---
[[a#h|alias]] ![alt](https://example.org/?signature=abc)
## Empty
_없음_
''',c)
        self.assertTrue(m['is_self_evidence'])
        self.assertEqual(m['page_id'],'aabb')
        self.assertEqual(l,[('mirror/notes/b.md','source'),('a','wikilink')])
        self.assertEqual(ch,['Sample\nalias alt'])

    def test_split(self):
        m,ch,_ = parse('wiki/index.md','---\nbad: [\n---\n# Mock\n## H\n'+'abc'*100,c)
        self.assertGreater(len(ch),4)
        self.assertTrue(all(t.startswith('Mock') for t in ch))
        self.assertEqual(ch[1][-8:],ch[2].splitlines()[-1][:8])

    def test_prefix(self):
        e = FastEmbedProvider(c)
        e.model = Mock()
        e.model.embed.return_value=[Mock()]
        e.embed_passages(['a'])
        e.model.embed.assert_called_with(['passage: a'],batch_size=16)
        e.embed_query('b')
        e.model.embed.assert_called_with(['query: b'],batch_size=16)

    def test_templates(self):
        _,chunks,links=parse('mirror/notes/x.md',"""# x
> 💡 **스택 노트 작성 6원칙**
1. **하나의 노트에는 하나의 생각만** 담습니다.
1. **제목은 본문을 요약한 한 문장**으로, **나만의 말**로 씁니다.
1. **복사한 문장**은 `**분류**`에서** **`**레퍼런스**`로 표시합니다.
1. **출처**에는 책, 영상, 대화, 또는 다른 노트 등 **떠오른 맥락**을 적습니다.
1. **유사・대비・분기・자유 연상** 등 다양한 방식으로 **다른 노트와 연결**합니다.
1. **연결 이유**에는 이 노트에서 다른 노트로 연결하게 된\u00a0**생각의 흐름**을 짧게 기록합니다.
- **출처 : **
내 생각
**출처 :** 책
### **연결 이유**
[[기억]]
### 노트
| | |
|---|---|
| 기간 |  |
## 내용
| 시작 | 내일 |
## 메모""",Config(Path(),Path()))
        self.assertEqual(chunks,['x\n내 생각\n**출처 :** 책\n### **연결 이유**\n기억\n## 내용\n| 시작 | 내일 |'])
        self.assertEqual(links,[('기억','wikilink')])

    def test_book(self):
        _,chunks,_=parse('mirror/books/x.md',"""### 읽기 전
#### 호기심 도우미
- 목차의 제목, 세부 목차를 보고 예상되는 내용은?
#### 구조화 도우미
- 새롭게 얻은 지식이 있는가.
### 한 줄 요약
독서 기록
**핵심 구조화**
### 실행 계획""",c)
        self.assertEqual(chunks,['x\n### 한 줄 요약\n독서 기록'])

    def test_diary(self):
        _,chunks,links=parse('mirror/diary/x.md',"""# x
**날짜:** [[date]]
**상태:** 완료
**하이라이트:**
## 일기장
- 모든 일기
- 가족
**1. Story : 질문**
2. Feelings : 질문
→ 나에 대한 인사이트는 메타인지를 키워주는 안내
-
![]()![사진](file.png) 일기""",c)
        self.assertEqual(chunks,['x\n- 가족\n사진 일기'])
        self.assertEqual(links,[('date','wikilink')])

    def test_relations(self):
        names = ['영역·자원','프로젝트','연결된 할일','연결된 노트','연결된 책']
        relations = ''.join(f'## {h}\n- [[item{i}|alias{i}]]\n' for i,h in enumerate(names))
        for folder,main in [('notes','내용'),('projects','메모')]:
            body = f'## {main}\n본문\n## 목표\n- 직접 작성'
            _,chunks,links = parse(f'mirror/{folder}/x.md','intro\n'+relations+body,c)
            self.assertEqual(chunks,['x\nintro\n'+body])
            self.assertEqual(links,[(f'item{i}','wikilink') for i in range(len(names))])

    def test_relation_boundaries(self):
        body = '## 프로젝트\n- 제목'
        self.assertEqual(parse('wiki/self/x.md',body,c)[1],['x\n'+body])
        diary = body+'\n설명\n## 일기장\n- [[book]]'
        self.assertEqual(parse('mirror/diary/x.md',diary,c)[1:],(['x\n'+body+'\n설명'],[('book','wikilink')]))

    def test_new_sections(self):
        big = Config(Path(),Path())
        routine = """# r
| 루틴 유형 | 습관 |
## 생성된 반복 할 일
- [[mirror/tasks/a|a]]
## 내용
### 할 일 관리
이 루틴에 연결된 할 일들을 미리 생성하고 계획하세요. 완료 이력도 확인할 수 있습니다.
    > 💡 
### 습관 형성 도우미
  <details><summary>**1. 분명하게 만들기**</summary>
    > 💡 **나는 [**언제**] [**어디서**] [**어떤 행동**]을 할 것이다.**
    > 💡 **이 습관을 완료하면 [**즉각적인 보상**]을 받는다.**
</details>
  <details><summary>**메모**</summary>
    직접 쓴 계획
</details>"""
        _,chunks,links = parse('mirror/routines/r.md',routine,big)
        self.assertEqual(chunks,['r\n| 루틴 유형 | 습관 |\n### 습관 형성 도우미\n\n  **메모**\n    직접 쓴 계획'])
        self.assertEqual(links,[('mirror/tasks/a','wikilink')])
        note = '**URL:** https://e.com\n## 루틴\n- [[x|x]]\n## 일별 요약\n- [[d|d]]\n## 책\n- [[b|b]]\n## 내용\n본문'
        self.assertEqual(parse('mirror/notes/n.md',note,big)[1],['n\n## 내용\n본문'])

    def test_retro_prompts(self):
        retro = """## 내용
> ⚠️ **프로젝트의 중간 작업물들을 정리해서 노트로 저장해주세요.**
  다음 프로젝트를 더 쉽게 만들어 줄 소중한 자산이 됩니다. 
- 어떤 요인들이 프로젝트를 성공하게 만들었나요?
- 같은 실수를 하지 않으려면?
  - 답"""
        self.assertEqual(parse('mirror/notes/r.md',retro,Config(Path(),Path()))[1],['r\n- 같은 실수를 하지 않으려면?\n  - 답'])
