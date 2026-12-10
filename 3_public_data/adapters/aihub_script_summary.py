"""AI Hub 방송 콘텐츠 대본 요약 데이터(591): KBS 방송 대본에서 잘라 낸 지문 + 요약.

원본: 라벨링데이터 TL1.zip, VL1.zip. 한 파일이 지문 하나
  {Meta: {doc_id, doc_type, doc_name, doc_origin, publisher, published_year, passage_id, passage},
   Annotation: {Summary1, Summary2, Summary3}}.
폴더가 3sent면 한 문장 요약(Summary1)과 세 문장 요약(Summary2), 20per면 한 문장 요약과
분량 20% 요약(Summary3)이 있다. 원천데이터 zip은 지문이 같아 쓰지 않는다. 시간 정보와 평가 분할은 없다.
"""
import hashlib
import re

import common_schema as cs
from adapters.aihub import json_members, locate, read_member   # locate는 변환 흐름이 쓴다

DATASET = {
    'dataset_id': 'aihub_script_summary',
    'name': 'AI Hub 방송 콘텐츠 대본 요약 데이터',
    'source_url': 'https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=591',
    'license': 'AI Hub 이용정책',
    'commercial_use': '영리 목적 연구·개발 가능. 제3자 제공 금지, 국외 반출은 별도 합의',
    'language': 'ko',
    'content_kind': '방송 대본 지문(시사, 교양, 예능, 드라마, 역사)',
    'modalities': ['text'],
    'tasks': ['summary'],
    'has_time_info': False,
    'citation': '한국지능정보사회진흥원 AI Hub, 방송 콘텐츠 대본 요약 데이터(2021, 주관 와이즈넛)',
}

# 평가에 쓰는 검증 분할을 먼저 읽는다. 원본에 평가(test) 분할은 없다.
FILES = [('validation', 'VL1.zip'), ('train', 'TL1.zip')]
SUMMARIES = [('Summary1', 'one_sentence'), ('Summary2', 'three_sentences'), ('Summary3', 'twenty_percent')]

_SPEAKER = re.compile(r'^([^\]\n]{1,30})\](.*)$', re.S)
_FILE_NAME = re.compile(r'\.(txt|vtt)$')
_EPISODE = re.compile(r'^(.*?\D)(\d{2,4})$')
_DATE = re.compile(r'(?<!\d)((?:19|20)\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)')


def _program(meta):
    """제목·회차·방송일을 doc_name과 doc_origin에서 뽑는다.

    doc_name이 원본 파일 이름이면("51114_DC_걸어서세계속으로114_2016058009.txt") doc_origin이
    "제목+회차"("걸어서세계속으로114")이고, 파일 이름에 여덟 자리 날짜가 있기도 하다.
    doc_name이 파일 이름이 아니면 그 자체가 방송분의 제목이다.
    """
    year = int(meta['published_year']) if str(meta['published_year']).isdigit() else None
    origin = cs.clean_text(meta['doc_origin']) or cs.clean_text(meta['doc_name'])
    episode = air_date = None
    title = meta['doc_name']
    if not cs.slug(origin):       # 제목 자리에 기호만 있는 원본이 있다
        origin = title = meta['doc_id']
    if _FILE_NAME.search(meta['doc_name']):
        numbered = _EPISODE.match(origin)
        if numbered:
            origin, episode = numbered.group(1).strip(), int(numbered.group(2))
        title = origin
        # .vtt 이름의 날짜는 여러 프로그램이 같은 값을 써서 방송일로 보지 않는다
        dated = _DATE.search(meta['doc_name']) if meta['doc_name'].endswith('.txt') else None
        if dated and int(dated.group(1)) == year:      # 연도가 다르면 방송일이 아닌 번호일 수 있다
            air_date = '-'.join(dated.groups())
    return title, cs.program(origin, episode=episode, year=year, genre=[meta['doc_type'].lower()],
                             air_date=air_date, broadcaster=meta['publisher'] or None, year_in_key=False)


def _segments(passage):
    """줄마다 "화자]대사"면 대사, 아니면 지문·해설."""
    for line in passage.split('\n'):
        spoken = _SPEAKER.match(line)
        if spoken:
            yield cs.segment('dialogue', spoken.group(2), speaker=spoken.group(1))
        else:
            yield cs.segment('description', line)


def read(raw_dir, note):
    seen_text, seen_doc = {}, {}       # 지문의 해시, 대본 ID → 먼저 읽은 분할
    for split, name in FILES:
        for path, data in json_members(locate(raw_dir, name)):
            meta = data['Meta']
            key = meta['passage_id']
            digest = hashlib.sha256(meta['passage'].encode('utf-8')).digest()
            if seen_text.setdefault(digest, split) != split:
                note('검증 분할과 지문이 같은 학습 레코드(남김)', key)
            if seen_doc.setdefault(meta['doc_id'], split) != split:
                note('검증 분할과 같은 대본에서 나온 학습 레코드(남김)', key)
            annotations = [{'task': 'summary', 'kind': kind, 'segment_index': None, 'text': data['Annotation'][field]}
                           for field, kind in SUMMARIES if (data['Annotation'].get(field) or '').strip()]
            if not annotations:
                note('요약 없는 지문(변환 제외)', key)
                continue
            title, program = _program(meta)
            yield cs.record('aihub_script_summary', key, split, 'passage', 'ko', title, program,
                            list(_segments(meta['passage'])), annotations, f'{name}:{path}')


def trace(raw_dir, rec):
    """변환된 레코드를 원본 파일과 대조한다. 다르면 이유를, 같으면 None을 돌려준다."""
    name, _, member = rec['source']['file'].partition(':')
    data = read_member(locate(raw_dir, name), member)
    if data['Meta']['passage_id'] != rec['source']['key']:
        return '원본의 passage_id가 다름'
    expected = [cs.clean_text(seg['text']) for seg in _segments(data['Meta']['passage'])]
    if [seg['text'] for seg in rec['segments']] != [text for text in expected if text]:
        return '본문이 원본과 다름'
    summaries = [cs.clean_text(data['Annotation'][field]) for field, _ in SUMMARIES if (data['Annotation'].get(field) or '').strip()]
    if [ann['text'] for ann in rec['annotations']] != summaries:
        return '요약이 원본과 다름'
    return None
