"""MovieSum: 영화 시나리오(XML) + 위키백과 줄거리 요약.

원본: train/val/test.jsonl, 한 줄이 영화 한 편({movie_name, imdb_id, script, summary}).
script는 <script><scene>...</scene></script>이며 장면 아래에 stage_direction, scene_description,
character, parenthetical, dialogue가 순서대로 놓인다. 시간 정보는 없다.
"""
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import common_schema as cs

DATASET = {
    'dataset_id': 'moviesum',
    'name': 'MovieSum',
    'source_url': 'https://huggingface.co/datasets/rohitsaxena/MovieSum',
    'license': 'CC BY-NC 4.0',
    'commercial_use': '불가(비영리 조건)',
    'language': 'en',
    'content_kind': '영화 시나리오',
    'modalities': ['text'],
    'tasks': ['summary'],
    'has_time_info': False,
    'citation': 'Saxena & Keller, MovieSum: An Abstractive Summarization Dataset for Movie Screenplays, Findings of ACL 2024',
}

# 평가 분할을 먼저 읽는다. 같은 레코드가 여러 분할에 있으면 평가 쪽을 남기기 위함이다.
FILES = [('test', 'test.jsonl'), ('validation', 'val.jsonl'), ('train', 'train.jsonl')]
SEGMENT_TYPES = {'stage_direction': 'scene_heading', 'scene_description': 'description',
                 'parenthetical': 'parenthetical', 'dialogue': 'dialogue'}
# 원본의 토큰화 표기(-LRB-, -RRB- 등)를 괄호로 되돌린다.
BRACKETS = {'-LRB-': '(', '-RRB-': ')', '-LSB-': '[', '-RSB-': ']', '-LCB-': '{', '-RCB-': '}'}
_BRACKET = re.compile('|'.join(BRACKETS))


def _text(element):
    return _BRACKET.sub(lambda m: BRACKETS[m.group()], ''.join(element.itertext()))


def parse_script(xml_text, note):
    segments = []
    for scene_index, scene in enumerate(ET.fromstring(xml_text)):
        speaker = None
        for element in scene:
            if element.tag == 'character':
                speaker = _text(element)
            elif element.tag in SEGMENT_TYPES:
                kind = SEGMENT_TYPES[element.tag]
                if kind in ('scene_heading', 'description'):
                    speaker = None      # 지문이 끼면 화자가 이어지지 않는다
                segments.append(cs.segment(kind, _text(element), scene_index=scene_index,
                                           speaker=speaker if kind in ('parenthetical', 'dialogue') else None))
            else:
                note('미지원 XML 태그', element.tag)
    return segments


def read(raw_dir, note):
    """공통 레코드를 차례로 내놓는다. note(종류, 대상)로 원본의 문제를 알린다."""
    raw_dir = Path(raw_dir)
    for split, name in FILES:
        with open(raw_dir / name, encoding='utf-8') as lines:
            for line in lines:
                row = json.loads(line)
                key = row['movie_name']
                title, _, year = key.rpartition('_')        # "8MM_1999"
                if not (title and year.isdigit()):
                    title, year = key, None
                try:
                    segments = parse_script(row['script'], note)
                except ET.ParseError:
                    note('XML 해석 실패', key)
                    continue
                yield cs.record(
                    'moviesum', key, split, 'movie', 'en', title,
                    cs.program(title, year=int(year) if year else None), segments,
                    [{'task': 'summary', 'kind': 'full', 'segment_index': None, 'text': row['summary']}], name,
                    external_ids={'imdb_id': row['imdb_id'] or None})
