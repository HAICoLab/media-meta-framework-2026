"""AI Hub 방송 콘텐츠 대화체 음성인식 데이터(463, 71314): 방송 음성의 전사.

원본: 라벨링데이터 zip. 한 파일이 음성 파일 하나의 전사
  {metadata: {title, date, media, publisher, 프로그램, 분야, ...}, speaker: [...],
   utterance: [{id, start, end, speaker_id, form, original_form, ...}]}.
463(2021)과 71314(2022)는 구조가 같고 필드 이름만 조금 다르다. 2022년 데이터에는 발화별 의도(intent)와
주제 구간의 요약(summary)이 더 있다. 레코드 하나는 음성 파일 하나이며, 시각은 음성 파일 시작 기준 초다.

본문은 발음대로 적은 original_form이다. 숫자·영문을 함께 적은 form("(십 년)/(10년)")과 화자의 나이·성별·역할,
잡음·배경음 표시, 용어·끝점 라벨은 옮기지 않는다(source.file로 원본을 찾을 수 있다).
음성 원본은 받지 않았다. 평가 분할은 없다.
"""
from datetime import date

import common_schema as cs
from adapters import aihub


class Adapter:
    """변환 흐름이 쓰는 DATASET, FILES, locate, read를 데이터셋별로 갖는다."""

    locate = staticmethod(aihub.locate)

    def __init__(self, dataset, files, program_field, genre_field):
        self.DATASET, self.FILES = dataset, files
        self.program_field, self.genre_field = program_field, genre_field

    def read(self, raw_dir, note):
        dataset_id = self.DATASET['dataset_id']
        for split, name in self.FILES:
            for path, data in aihub.json_members(aihub.locate(raw_dir, name)):
                meta = data['metadata']
                key = meta['title']
                title = cs.clean_text(meta.get(self.program_field))
                if not title:
                    note('프로그램 제목 없음(파일 이름으로 대신함)', key)
                    title = key
                air_date = _air_date(meta.get('date'))
                if air_date is None:
                    note('읽을 수 없는 방송일', f'{key}: {meta.get("date")!r}')
                known = {speaker['id'] for speaker in data['speaker']}
                segments, annotations = [], []
                for position, utterance in enumerate(data['utterance']):
                    speaker = utterance['speaker_id'] if utterance['speaker_id'] in known else None
                    if speaker is None:
                        note('화자를 알 수 없는 발화', utterance['id'])
                    segments.append(cs.segment('dialogue', utterance['original_form'], speaker=speaker,
                                               start_sec=_seconds(utterance['start']), end_sec=_seconds(utterance['end'])))
                    for label in utterance.get('intent') or []:
                        annotations.append({'task': 'intent', 'segment_index': position, 'label': label})
                    if (utterance.get('summary') or '').strip():
                        annotations.append({'task': 'summary', 'kind': 'topic', 'segment_index': position,
                                            'text': utterance['summary']})
                genre = cs.clean_text(meta.get(self.genre_field))
                yield cs.record(
                    dataset_id, key, split, 'recording', 'ko', title,
                    cs.program(title, year=int(air_date[:4]) if air_date else None, genre=[genre] if genre else [],
                               air_date=air_date, broadcaster=meta.get('publisher') or None, year_in_key=False),
                    segments, annotations, f'{name}:{path}', time_base='recording')

    def trace(self, raw_dir, rec):
        """변환된 레코드를 원본 파일과 대조한다. 다르면 이유를, 같으면 None을 돌려준다."""
        name, _, member = rec['source']['file'].partition(':')
        data = aihub.read_member(aihub.locate(raw_dir, name), member)
        if data['metadata']['title'] != rec['source']['key']:
            return '원본의 title이 다름'
        expected = [(cs.clean_text(u['original_form']), _seconds(u['start']), _seconds(u['end'])) for u in data['utterance']]
        if [(s['text'], s['start_sec'], s['end_sec']) for s in rec['segments']] != [e for e in expected if e[0]]:
            return '본문 또는 시각이 원본과 다름'
        return None


def _seconds(value):
    """"14.626" 또는 14.626 → 14.626. 읽을 수 없으면 None."""
    try:
        return round(float(value), 3)
    except (TypeError, ValueError):
        return None


def _air_date(value):
    """"20210131" → "2021-01-31". 달력에 없는 날이거나 데이터 구축 이후의 날짜면 None."""
    text = cs.clean_text(value) or ''
    try:
        day = date(int(text[:4]), int(text[4:6]), int(text[6:8])) if len(text) == 8 else None
    except ValueError:
        day = None
    return day.isoformat() if day and 1950 <= day.year <= 2023 else None


def _dataset(dataset_id, name, number, year, tasks):
    return {
        'dataset_id': dataset_id, 'name': name,
        'source_url': f'https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn={number}',
        'license': 'AI Hub 이용정책',
        'commercial_use': '영리 목적 연구·개발 가능. 제3자 제공 금지, 국외 반출은 별도 합의',
        'language': 'ko',
        'content_kind': '방송(TV·라디오) 음성의 전사',
        'modalities': ['text'],
        'tasks': tasks,
        'has_time_info': True,
        'citation': f'한국지능정보사회진흥원 AI Hub, {name}({year}, 주관 솔트룩스)',
    }


# 평가에 쓰는 검증 분할을 먼저 읽는다.
V2021 = Adapter(
    _dataset('aihub_broadcast_asr_2021', 'AI Hub 방송 콘텐츠 대화체 음성인식 데이터', 463, 2021, ['asr']),
    [('validation', 'VL1.zip')] + [('train', f'TL{n}.zip') for n in range(1, 11)],
    'program_title', 'domain')
_GENRES = ['교양', '문화', '시사', '예능', '예술', '지식교육', '토론', '토크쇼']
V2022 = Adapter(
    _dataset('aihub_broadcast_asr_2022', 'AI Hub 방송콘텐츠 대화체 음성인식 데이터', 71314, 2022,
             ['asr', 'intent', 'summary']),
    [('validation', f'VL_{genre}.zip') for genre in _GENRES] + [('train', f'TL_{genre}.zip') for genre in _GENRES],
    'program', 'category')
