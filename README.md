# 로컬 볼트 검색

Windows PowerShell에서 프로젝트 폴더로 이동한 뒤 Python 3.12로 설치합니다.

```powershell
python -m venv .venv
$py = '.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

.env에서 OBSIDIAN_VAULT를 실제 볼트 루트로 지정합니다. 프로세스 환경 변수, .env.local, .env 순으로 우선합니다. 데이터 폴더는 볼트 밖에 둡니다.

```powershell
$cli = 'scripts/wiki_search.py'
& $py $cli index --layer wiki
& $py $cli index --layer all
& $py $cli index --paths wiki/self/example.md --deleted wiki/self/old.md --json
& $py $cli search '독서 계획' --layer wiki --section self knowledge --with-links
& $py $cli search '기록' --mode keyword --exclude-ai --self-only
& $py $cli related wiki/self/example.md --target-layer wiki --top-k 5
& $py $cli neighbors wiki/self/example.md
& $py $cli status
& $py -m unittest discover -s tests
```

모든 명령에서 --json을 지원합니다. 기본 검색은 벡터와 FTS5 순위를 결합합니다. 검색에서 메타 페이지를 포함하려면 --include-meta, 메타 페이지만 보려면 --section meta를 사용합니다. related는 저장된 청크 간 최대 코사인 유사도와 제목 및 본문 키워드 순위를 결합합니다. JSON의 score는 결합 점수이며 cosine은 벡터 후보에만 제공됩니다. related는 기본적으로 양방향 연결 문서와 메타 문서를 제외합니다. --include-linked로 연결 문서도 표시합니다. neighbors는 아직 색인되지 않은 대상도 원래 경로로 표시합니다.

FastEmbed 0.10의 기본 목록에 없는 multilingual-e5-small은 공식 INT8 ONNX 가중치와 평균 풀링으로 등록합니다. 최초 실행 시 모델 파일을 받아 data/models에 저장합니다. 이후 완전 오프라인 실행은 `$env:HF_HUB_OFFLINE='1'`로 지정합니다. 노트와 질의는 로컬에서 처리하고 종료 시 메모리를 반환합니다.

모델을 바꾸면 `index --rebuild`로 전체 색인을 다시 만드세요. 청크 설정 변경 시 --force를 사용하세요. 중단되면 같은 색인 명령을 다시 실행하세요. status는 미색인 문서의 경로만 세고 기존 문서는 해시로 비교합니다. data에는 원문 일부와 벡터가 있으므로 공유하지 마세요.
