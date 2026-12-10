"""공통 레코드(스키마 초안 v0.2)의 구성·정제·검증.

레코드 하나는 분할이 정해지는 최소 콘텐츠 단위(영화, 클립, 대화, 지문, 녹음 파일)다.
본문은 순서가 있는 segments, 과제별 정답은 annotations에 둔다.
필드 요약은 README.md에, 필드 전체와 데이터셋별 대응표는 결과물 문서 common_schema.md에 있다.
"""
import hashlib
import json
import re
import unicodedata

SCHEMA_VERSION = '0.2'

SPLITS = ('train', 'validation', 'test')
CONTENT_TYPES = ('movie', 'episode', 'clip', 'dialogue', 'passage', 'recording')
SEGMENT_TYPES = ('scene_heading', 'description', 'parenthetical', 'dialogue')
TIME_BASES = ('clip', 'episode', 'recording', None)

RECORD_FIELDS = ['schema_version', 'content_id', 'dataset_id', 'split', 'content_type', 'language',
                 'title', 'program', 'external_ids', 'time_base', 'segments', 'annotations', 'source']
PROGRAM_FIELDS = ['key', 'title', 'season', 'episode', 'episode_end', 'year', 'air_date', 'broadcaster', 'genre']
SEGMENT_FIELDS = ['index', 'type', 'speaker', 'text', 'start_sec', 'end_sec', 'scene_index']
# 과제별 정답 필드. 모든 정답은 task를 가진다.
ANNOTATION_FIELDS = {
    'summary': ['task', 'kind', 'segment_index', 'text'],
    'qa': ['task', 'source_id', 'question', 'choices', 'answer_index', 'start_sec', 'end_sec'],
    'emotion': ['task', 'segment_index', 'label'],
    'sentiment': ['task', 'segment_index', 'label'],
    'intent': ['task', 'segment_index', 'label'],
}
# 요약의 종류. full은 레코드 전체의 줄거리, topic은 segment_index에서 끝나는 주제 구간의 요약이다.
SUMMARY_KINDS = ('full', 'one_sentence', 'three_sentences', 'twenty_percent', 'topic')
_DATE = re.compile(r'\d{4}-\d{2}-\d{2}')

_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​﻿]')


def clean_text(value):
    """표기 정규화: NFC, 제어 문자 제거, 연속 공백·줄바꿈을 공백 하나로."""
    if value is None:
        return None
    value = unicodedata.normalize('NFC', str(value))
    value = _CONTROL.sub('', value)
    return re.sub(r'\s+', ' ', value).strip()


def slug(value):
    """프로그램 연계 키: 소문자 영숫자·한글만 남기고 나머지는 밑줄."""
    value = unicodedata.normalize('NFKC', value).lower().replace("'", '')
    return re.sub(r'[^0-9a-z가-힣]+', '_', value).strip('_')


def program(title, season=None, episode=None, episode_end=None, year=None, genre=None,
            air_date=None, broadcaster=None, year_in_key=True):
    """year_in_key: 영화는 제목이 같은 다른 작품을 연도로 구분한다. 방송 프로그램은 False로 둔다."""
    key = slug(title) + (f'_{year}' if year and year_in_key else '')
    return {'key': key, 'title': title, 'season': season, 'episode': episode, 'episode_end': episode_end,
            'year': year, 'air_date': air_date, 'broadcaster': broadcaster, 'genre': genre or []}


def segment(kind, text, speaker=None, start_sec=None, end_sec=None, scene_index=None):
    """index는 clean_record가 매긴다."""
    return {'index': None, 'type': kind, 'speaker': speaker, 'text': text,
            'start_sec': start_sec, 'end_sec': end_sec, 'scene_index': scene_index}


def record(dataset_id, key, split, content_type, language, title, program_info, segments,
           annotations, source_file, time_base=None, external_ids=None):
    ids = {'etri_content_id': None}      # ETRI 콘텐츠 ID 체계가 정해지면 채운다
    ids.update(external_ids or {})
    return {'schema_version': SCHEMA_VERSION, 'content_id': f'{dataset_id}:{key}',
            'dataset_id': dataset_id, 'split': split, 'content_type': content_type,
            'language': language, 'title': title, 'program': program_info, 'external_ids': ids,
            'time_base': time_base, 'segments': segments, 'annotations': annotations,
            'source': {'file': source_file, 'key': key}}


def _clean_span(item, issues):
    """시작·끝 시각이 뒤집혔거나 음수면 둘 다 비운다."""
    start, end = item.get('start_sec'), item.get('end_sec')
    if start is None and end is None:
        return
    if start is None or end is None or start < 0 or end < start:
        issues.append('잘못된 시간 구간')
        item['start_sec'] = item['end_sec'] = None


def clean_record(rec):
    """글자 정규화, 빈 본문 제거, 시간 점검, 순번 부여. 발견한 문제 종류의 목록을 돌려준다.

    본문 하나를 가리키는 정답의 segment_index는 어댑터가 준 segments 목록의 위치이며,
    빈 본문을 지운 뒤의 순번으로 다시 맞춘다. 가리키던 본문이 지워진 정답은 함께 버린다.
    """
    issues = []
    rec['title'] = clean_text(rec['title'])
    kept, new_index = [], {}
    for old, seg in enumerate(rec['segments']):
        seg['text'] = clean_text(seg['text'])
        seg['speaker'] = clean_text(seg['speaker']) or None
        if not seg['text']:
            issues.append('빈 본문 제거')
            continue
        _clean_span(seg, issues)
        new_index[old] = seg['index'] = len(kept)
        kept.append(seg)
    rec['segments'] = kept

    annotations = []
    for ann in rec['annotations']:
        for field in ('text', 'question', 'label'):
            if field in ann:
                ann[field] = clean_text(ann[field])
        if 'choices' in ann:
            ann['choices'] = [clean_text(choice) for choice in ann['choices']]
        if ann.get('segment_index') is not None:
            if ann['segment_index'] not in new_index:
                issues.append('본문 없는 정답 제거')
                continue
            ann['segment_index'] = new_index[ann['segment_index']]
        if 'start_sec' in ann:
            _clean_span(ann, issues)
        annotations.append(ann)
    rec['annotations'] = annotations
    return issues


def body_hash(rec):
    """본문과 정답이 모두 같은 레코드를 찾기 위한 값. 본문이 없으면 None."""
    if not rec['segments']:
        return None
    body = [[s['type'], s['speaker'], s['text'], s['start_sec'], s['end_sec']] for s in rec['segments']]
    payload = json.dumps([rec['dataset_id'], body, rec['annotations']], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_span(item, where, errors):
    start, end = item['start_sec'], item['end_sec']
    if (start is None) != (end is None):
        errors.append(f'{where}: 시작·끝 시각 중 하나만 있음')
    elif start is not None and not (_is_number(start) and _is_number(end) and 0 <= start <= end):
        errors.append(f'{where}: 시간 구간이 올바르지 않음')


def validate_record(rec):
    """스키마 위반 목록을 돌려준다. 빈 목록이면 통과."""
    errors = []
    if list(rec) != RECORD_FIELDS:
        return [f'레코드 필드 불일치: {list(rec)}']
    if rec['schema_version'] != SCHEMA_VERSION:
        errors.append('schema_version 불일치')
    if not rec['content_id'].startswith(rec['dataset_id'] + ':'):
        errors.append('content_id는 "<dataset_id>:<키>" 형식이어야 함')
    if rec['split'] not in SPLITS:
        errors.append(f'알 수 없는 split: {rec["split"]}')
    if rec['content_type'] not in CONTENT_TYPES:
        errors.append(f'알 수 없는 content_type: {rec["content_type"]}')
    if rec['time_base'] not in TIME_BASES:
        errors.append(f'알 수 없는 time_base: {rec["time_base"]}')
    if not rec['title'] or not rec['language']:
        errors.append('title·language는 비울 수 없음')
    if list(rec['program']) != PROGRAM_FIELDS or not rec['program']['key']:
        errors.append('program 필드 불일치')
    elif rec['program']['air_date'] is not None and not _DATE.fullmatch(rec['program']['air_date']):
        errors.append('program.air_date는 YYYY-MM-DD여야 함')
    if 'etri_content_id' not in rec['external_ids']:
        errors.append('external_ids.etri_content_id 없음')
    if list(rec['source']) != ['file', 'key']:
        errors.append('source 필드 불일치')

    timed = False
    for position, seg in enumerate(rec['segments']):
        where = f'segments[{position}]'
        if list(seg) != SEGMENT_FIELDS:
            errors.append(f'{where}: 필드 불일치')
            continue
        if seg['index'] != position:
            errors.append(f'{where}: index가 순번과 다름')
        if seg['type'] not in SEGMENT_TYPES:
            errors.append(f'{where}: 알 수 없는 type {seg["type"]}')
        if not seg['text']:
            errors.append(f'{where}: 빈 본문')
        _check_span(seg, where, errors)
        timed = timed or seg['start_sec'] is not None
    if timed and rec['time_base'] is None:
        errors.append('시각이 있는데 time_base가 없음')

    for position, ann in enumerate(rec['annotations']):
        where = f'annotations[{position}]'
        fields = ANNOTATION_FIELDS.get(ann.get('task'))
        if fields is None:
            errors.append(f'{where}: 알 수 없는 task {ann.get("task")}')
        elif list(ann) != fields:
            errors.append(f'{where}: 필드 불일치')
        elif ann['task'] == 'summary':
            if not ann['text']:
                errors.append(f'{where}: 빈 요약')
            if ann['kind'] not in SUMMARY_KINDS:
                errors.append(f'{where}: 알 수 없는 요약 종류 {ann["kind"]}')
            index = ann['segment_index']       # 레코드 전체의 요약이면 None
            if index is not None and not (isinstance(index, int) and 0 <= index < len(rec['segments'])):
                errors.append(f'{where}: segment_index 범위 밖')
        elif ann['task'] == 'qa':
            if not ann['question'] or len(ann['choices']) < 2:
                errors.append(f'{where}: 질문 또는 보기가 부족함')
            answer = ann['answer_index']       # 정답이 공개되지 않은 문항은 None
            if answer is not None and not (isinstance(answer, int) and 0 <= answer < len(ann['choices'])):
                errors.append(f'{where}: answer_index 범위 밖')
            _check_span(ann, where, errors)
        else:
            index = ann['segment_index']
            if not (isinstance(index, int) and 0 <= index < len(rec['segments'])):
                errors.append(f'{where}: segment_index 범위 밖')
            if not ann['label']:
                errors.append(f'{where}: 빈 label')
    return errors
