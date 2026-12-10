"""TVQA: 미국 드라마 6편의 60~90초 클립 자막 + 5지선다 질의응답.

원본(압축을 푼 폴더):
  tvqa_qa_release/tvqa_{train,val,test_public}.jsonl  문항({qid, q, a0..a4, answer_idx, ts, vid_name, show_name})
  tvqa_subtitles/<vid_name>.srt                        클립 자막. 본문 앞에 "(화자:)"가 붙기도 한다
레코드 하나는 클립 하나이며, 그 클립의 문항을 모두 담는다. 시각은 클립 시작 기준 초다.
test_public은 정답(answer_idx)이 공개되지 않아 answer_index가 null이다.
영상 프레임은 별도 신청이 필요해 다루지 않는다.
"""
from collections import defaultdict
import json
import math
from pathlib import Path
import re

import common_schema as cs

DATASET = {
    'dataset_id': 'tvqa',
    'name': 'TVQA',
    'source_url': 'https://github.com/jayleicn/TVQA',
    'license': '코드 저장소는 MIT. 자막·문항 데이터의 이용 조건은 별도 명시 없음(원 방송 저작권 존재)',
    'commercial_use': '확인 필요',
    'language': 'en',
    'content_kind': 'TV 드라마 클립',
    'modalities': ['text'],
    'tasks': ['qa'],
    'has_time_info': True,
    'citation': 'Lei et al., TVQA: Localized, Compositional Video Question Answering, EMNLP 2018',
}

FILES = [('test', 'tvqa_qa_release/tvqa_test_public.jsonl'), ('validation', 'tvqa_qa_release/tvqa_val.jsonl'),
         ('train', 'tvqa_qa_release/tvqa_train.jsonl')]
# vid_name 앞머리 → (공식 제목, 장르). The Big Bang Theory는 앞머리가 없다.
SHOWS = {
    '': ('The Big Bang Theory', ['sitcom']),
    'friends': ('Friends', ['sitcom']),
    'met': ('How I Met Your Mother', ['sitcom']),
    'house': ('House M.D.', ['medical drama']),
    'grey': ("Grey's Anatomy", ['medical drama']),
    'castle': ('Castle', ['crime drama']),
}
_VID = re.compile(r'(?:([a-z]+)_)?s(\d+)e(\d+)(?:-(\d+))?_seg\d+_clip_\d+')
_TIME = re.compile(r'(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)')
_SPEAKER = re.compile(r'\(([^()]{1,60}?):\)\s*')


def _seconds(h, m, s, ms):
    return round(int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000, 3)


def parse_srt(text):
    """자막 블록 → 본문 목록. 한 블록에 화자가 여럿이면 화자별로 나누고 같은 시각을 준다."""
    segments = []
    for block in re.split(r'\n\s*\n', text.replace('\r\n', '\n').strip()):
        lines = block.split('\n')
        at = next((i for i, line in enumerate(lines) if _TIME.search(line)), None)
        if at is None:
            continue
        t = _TIME.search(lines[at]).groups()
        start, end = _seconds(*t[:4]), _seconds(*t[4:])
        parts = _SPEAKER.split(' '.join(lines[at + 1:]))    # [앞말, 화자1, 말1, 화자2, 말2, ...]
        turns = [(None, parts[0])] + list(zip(parts[1::2], parts[2::2]))
        for speaker, words in turns:
            if words.strip():
                segments.append(cs.segment('dialogue', words, speaker=speaker, start_sec=start, end_sec=end))
    return segments


def _span(ts):
    """"76.01-84.2" → (76.01, 84.2). 원본의 "NaN-NaN"은 (None, None)."""
    try:
        start, end = (float(x) for x in ts.split('-'))
    except ValueError:
        return None, None
    return (None, None) if math.isnan(start) or math.isnan(end) else (start, end)


def read(raw_dir, note):
    raw_dir = Path(raw_dir)
    sub_dir = raw_dir / 'tvqa_subtitles'
    used = set()
    for split, name in FILES:
        clips = defaultdict(list)
        with open(raw_dir / name, encoding='utf-8') as lines:
            for line in lines:
                row = json.loads(line)
                clips[row['vid_name']].append(row)
        for vid, rows in clips.items():
            matched = _VID.fullmatch(vid)
            if not matched or (matched.group(1) or '') not in SHOWS:
                note('해석할 수 없는 vid_name', vid)
                continue
            prefix, season, episode, episode_end = matched.groups()
            title, genre = SHOWS[prefix or '']
            srt = sub_dir / f'{vid}.srt'
            if srt.exists():
                segments = parse_srt(srt.read_bytes().decode('utf-8-sig', 'replace'))
            else:
                segments = []
                note('자막 파일 없음', vid)
            used.add(vid)
            annotations = []
            for row in rows:
                start, end = _span(row['ts'])
                if start is None:
                    note('문항 근거 구간 없음(NaN)', f'qid {row["qid"]}')
                annotations.append({
                    'task': 'qa', 'source_id': str(row['qid']), 'question': row['q'],
                    'choices': [row[f'a{i}'] for i in range(5)],
                    'answer_index': row.get('answer_idx'), 'start_sec': start, 'end_sec': end})
            yield cs.record(
                'tvqa', vid, split, 'clip', 'en', title,
                cs.program(title, season=int(season), episode=int(episode),
                           episode_end=int(episode_end) if episode_end else None, genre=genre),
                segments, annotations, name, time_base='clip')
    for srt in sorted(sub_dir.glob('*.srt')):
        if srt.stem not in used:
            note('문항 없는 자막(변환 제외)', srt.stem)
