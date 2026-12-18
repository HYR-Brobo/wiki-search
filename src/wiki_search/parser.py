import re
from pathlib import PurePosixPath as Path
import yaml

LINK = re.compile(r'\[\[([^|\]\n]+)(?:\|([^\]\n]*))?\]\]')


GUIDE = set("""스택 노트 작성 6원칙
하나의 노트에는 하나의 생각만 담습니다.
제목은 본문을 요약한 한 문장으로, 나만의 말로 씁니다.
복사한 문장은 분류에서 레퍼런스로 표시합니다.
출처에는 책, 영상, 대화, 또는 다른 노트 등 떠오른 맥락을 적습니다.
유사・대비・분기・자유 연상 등 다양한 방식으로 다른 노트와 연결합니다.
연결 이유에는 이 노트에서 다른 노트로 연결하게 된 생각의 흐름을 짧게 기록합니다.
호기심 도우미
제목, 부제, 그림, 카피를 읽고 느낀점?
저자 소개, 이력, 인터넷검색으로 느낀점?
목차의 제목, 세부 목차를 보고 예상되는 내용은?
나에게 도움이 될 것이라 기대되는 내용은?
구조화 도우미
저자가 전하고 싶은 핵심 주장은 무엇인가.
핵심 주장에 대한 근거는 무엇인가.
내가 가진 문제를 해결해줄 수 있는 내용은 무엇인가.
나의 관심사와 관련된 내용이 있는가.
새롭게 얻은 지식이 있는가.
내 생각과 다르거나 나를 불편하게 만드는 내용이 있는가.
내 삶을 변화시키는 데 도움이 되는 내용이 있는가.
인용할만한 통계, 연구, 사례, 통찰은?
⚠️ 프로젝트의 중간 작업물들을 정리해서 노트로 저장해주세요.
다음 프로젝트를 더 쉽게 만들어 줄 소중한 자산이 됩니다.
이 루틴에 연결된 할 일들을 미리 생성하고 계획하세요. 완료 이력도 확인할 수 있습니다.
습관으로 만들고 싶은 루틴이라면, 아래를 채우며 행동을 설계해보세요. 1번만 채워도 효과가 있습니다.
제임스 클리어 『아주 작은 습관의 힘』의 행동 변화 4법칙을 기반으로 구성했습니다.
분명하게 만들기
나는 [언제] [어디서] [어떤 행동]을 할 것이다.
행동을 분명하게 만들고, 구체적인 시간과 장소를 정하면 습관 성공률을 높여줍니다. 추상적이거나 막연한 행동은 습관이 되기 어렵습니다. 완성한 문장은 짧게 줄여 이 페이지나 할 일의 제목으로 쓰면 좋습니다. ex) 저녁 9시에 거실 책상에서 책 1페이지를 읽는다. → 제목: 책 1페이지 읽기
매력적으로 만들기
이 습관을 한 후에, [좋아하는 일]을 한다.
좋아하는 일과 행동을 묶으면 시작하기 전의 저항이 줄어듭니다. 내가 좋아하는 일과 습관을 묶어보세요. 실행하고자 하는 동기를 증가시킬 수 있습니다. ex) 러닝머신을 타는 동안 넷플릭스 보기, 업무 이메일을 모두 처리한 직후 커피 1잔 마시기
하기 쉽게 만들기
2분 안에 끝낼 수 있게 줄이면? → [어떤 행동]
바로 시작할 수 있게 미리 준비해둘 것은? → [무엇을]
인간은 노력이 가장 적게 드는 행동에 끌립니다. 습관이 도전처럼 느껴지면 오래가지 못합니다. 시작 행동을 2분으로 줄이고, 필요한 것을 미리 꺼내두세요. ex) 2분 행동: 책 읽기 대신 1페이지 읽기 / 러닝하기 대신 운동화 신고 집 밖으로 나서기, 미리 준비: 일기장을 책상 위에 꺼내두기, 운동복과 신발을 미리 챙겨두기, 과일과 채소를 용기에 담아 미리 소분해두기
만족스럽게 만들기
이 습관을 완료하면 [즉각적인 보상]을 받는다.
습관이 이어지려면 완료한 직후에 ‘해냈다’는 느낌이 바로 와야 합니다. 이 페이지의 완료 기록과 연속 일수가 기본 보상이지만, 나만의 보상을 하나 더 정해두면 반복 가능성이 올라갑니다. ex) 운동을 마치면 저금통에 1,000원 넣기 / 집중 1시간을 마치면 게임 한 판 하기""".splitlines())


# Template questions kept only when an answer follows (like headings).
PROMPTS = {
    '어떤 요인들이 프로젝트를 성공하게 만들었나요?',
    '그 강점을 반복하거나 집중할 수 있는 방법은 무엇인가요?',
    '프로젝트 진행에서 잘 안 된 점이 있다면 무엇 때문인가요?',
    '같은 실수를 하지 않으려면?',
}


RELATION_HEADINGS = {
    '영역·자원', '목표', '프로젝트', '할일', '노트', '연결된 할일',
    '연결된 노트', '연결된 책', '일기장', '일기',
    '루틴', '생성된 반복 할 일', '일별 요약', '책',
}


def strip_relations(body):
    sections = re.split(r'(?m)(?=^## )', body)
    kept = sections[:1]
    for i, block in enumerate(sections[1:], 1):
        heading, _, content = block.partition('\n')
        name = heading[3:].strip()
        if name in ('내용', '메모'):
            kept.extend(sections[i:])
            break
        lines = (line.strip() for line in content.splitlines())
        if name in RELATION_HEADINGS and all(
                not line or line == '_없음_' or line.startswith('- ') for line in lines):
            continue
        kept.append(block)
    return ''.join(kept)


def clean_template(body,noise):
    kept = []
    populated = False
    for line in reversed(body.splitlines()):
        t = line.strip()
        plain = re.sub(r'^[>💡#\s-]*(?:\d+\.\s*)?', '', t.replace('**','').replace(chr(96),''))
        plain = ' '.join(plain.split())
        if (t and not plain and not t.startswith('```')) or noise.fullmatch(t) or plain in GUIDE or re.fullmatch(r'(출처|나의 이번 달 목표|한 줄 요약)\s*:',plain):
            continue
        if re.fullmatch(r'\|[^|]*\|\s*\||\|(?:\s*:?-+:?\s*\|)+',t):
            continue
        if re.match(r'^#{2,6}\s+',t) or t=='**핵심 구조화**' or plain in PROMPTS:
            if populated:
                kept.append(line.rstrip())
            populated = False
            continue
        if t:
            populated = True
        kept.append(line.rstrip())
    return re.sub(r'\n{3,}','\n\n','\n'.join(reversed(kept))).strip()


def eligible(rel):
    p = Path(rel)
    return (len(p.parts)>=2 and p.parts[0] in ('wiki','mirror') and
            p.suffix.lower()=='.md' and '.obsidian' not in p.parts and rel!='mirror/log.md')


def parse(rel,text,c):
    p = Path(rel)
    layer = p.parts[0]
    section = p.parts[1] if len(p.parts)>2 else 'meta'
    text = text.replace('\r\n','\n').lstrip('\ufeff')
    fm = {}
    m = re.match(r'^---[ \t]*\n(.*?)^---[ \t]*$',text,re.M|re.S)
    if m:
        try:
            obj = yaml.safe_load(m[1])
            if isinstance(obj,dict):
                fm = obj
        except (yaml.YAMLError,ValueError,RecursionError,OverflowError):
            pass
        text = text[m.end():]
    def field(key):
        return str(fm.get(key) or '').strip()
    heading = re.search(r'^# +(.+)$',text,re.M)
    title = field('title') or (heading[1].strip() if heading else p.stem)
    date = re.match(r'\d{4}-\d\d-\d\d',p.name)
    meta = dict(rel_path=rel,layer=layer,section=section,title=title,
                doc_type=field('type'),focus=field('focus'),category=field('category'),
                note_status=field('note_status'),status=field('status'),
                date=field('date') or field('created') or field('last_updated') or (date[0] if date else ''),
                page_id=field('notion_page_id').replace('-',''),
                is_ai_generated=field('category').replace(' ','')=='AI생성',
                is_self_evidence=section=='diary' or field('note_status')=='스택 노트')
    sources = fm.get('sources',[])
    if not isinstance(sources,list):
        sources = [sources]
    links = [(s.split('#')[0],'source') for s in sources if isinstance(s,str) and s.startswith(('mirror/','wiki/'))]
    def unwrap(m):
        target = m[1].split('#')[0].strip()
        if target:
            links.append((target,'wikilink'))
        return m[2] or Path(target).stem if target.endswith('.md') else m[2] or Path(target).name
    body = LINK.sub(unwrap,text)
    if layer == 'mirror':
        body = strip_relations(body)
    body = re.sub(r'!?\[([^\]]*)\]\(https?://[^)]+\)',r'\1',body)
    body = re.sub(r'https?://\S{40,}','',body)
    body = re.sub(r'(?m)^#{2,6} .+\n\s*(?:- )?_없음_\s*(?=^#|\Z)','',body)
    body = re.sub(r'(?m)^[ \t]*(?:- )?_없음_[ \t]*$','',body).strip()
    body = re.sub(r'!\[([^\]\n]*)\]\((?:[^()\n]|\([^()\n]*\))*\)',r'\1',body)
    noise = re.compile(
        r'#\s+'+re.escape(title)+r'|\*\*(?:날짜|상태|URL):\*\*.*|\*\*하이라이트:\*\*'
        r'|## 일기장|- 모든 일기|[-*]|(?:\*\*)?[1-5]\.\s*(?:Story|Feelings|Decisions|Insights|Actions)\s*:.*'
        r'|→\s*나에 대한 인사이트는 메타인지를 키워주는.*')
    body = re.sub(r'</?(?:details|summary)>','',body)
    body = clean_template(body,noise)
    header = title
    chunks = []
    parts = re.split(r'(?m)(?=^#{2,3} )',body) if len(body)>c.limit else [body]
    for part in parts:
        part = part.strip()
        if not part:
            continue
        h = part.splitlines()[0] if len(parts)>1 and part.startswith('##') else ''
        start = 0
        while start<len(part):
            end = start+c.limit
            if end<len(part):
                boundary = part.rfind('\n\n',start+max(c.limit//2,c.overlap+1),end)
                if boundary>0:
                    end = boundary
            context = header+(' '+h if h and start else '')
            chunks.append(context+'\n'+part[start:end].strip())
            if end>=len(part):
                break
            start = end-c.overlap
    return meta,chunks or [header],links
