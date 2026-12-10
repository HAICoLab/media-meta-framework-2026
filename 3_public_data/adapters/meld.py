"""MELD: 드라마 Friends의 대화별 발화 + 감정·감성 라벨.

원본: {train,dev,test}_sent_emo.csv, 한 줄이 발화 하나
  (Utterance, Speaker, Emotion, Sentiment, Dialogue_ID, Utterance_ID, Season, Episode, StartTime, EndTime).
Dialogue_ID는 분할 안에서만 유일하다. 레코드 하나는 대화 하나이며, 시각은 회차 시작 기준 초다.
발화 영상(MELD.Raw.tar.gz)은 다루지 않는다.
"""
from collections import defaultdict
import csv
from pathlib import Path

import common_schema as cs

DATASET = {
    'dataset_id': 'meld',
    'name': 'MELD (Multimodal EmotionLines Dataset)',
    'source_url': 'https://github.com/declare-lab/MELD',
    'license': 'GPL-3.0',
    'commercial_use': '검토 필요(카피레프트, 원 방송 저작권 존재)',
    'language': 'en',
    'content_kind': 'TV 드라마 대화',
    'modalities': ['text'],
    'tasks': ['emotion', 'sentiment'],
    'has_time_info': True,
    'citation': 'Poria et al., MELD: A Multimodal Multi-Party Dataset for Emotion Recognition in Conversations, ACL 2019',
}

FILES = [('test', 'test_sent_emo.csv'), ('validation', 'dev_sent_emo.csv'), ('train', 'train_sent_emo.csv')]
TITLE, GENRE = 'Friends', ['sitcom']


def _seconds(value):
    """"00:16:16,059" → 976.059. 읽을 수 없으면 None."""
    try:
        clock, _, ms = value.partition(',')
        h, m, s = (int(x) for x in clock.split(':'))
        return round(h * 3600 + m * 60 + s + int(ms or 0) / 1000, 3)
    except ValueError:
        return None


def read(raw_dir, note):
    raw_dir = Path(raw_dir)
    for split, name in FILES:
        dialogues = defaultdict(list)
        with open(raw_dir / name, encoding='utf-8-sig', newline='') as handle:
            for row in csv.DictReader(handle):
                dialogues[row['Dialogue_ID']].append(row)
        for dialogue_id, rows in dialogues.items():
            rows.sort(key=lambda row: int(row['Utterance_ID']))
            episodes = {(row['Season'], row['Episode']) for row in rows}
            if len(episodes) > 1:
                note('한 대화가 여러 회차에 걸침', f'{name} dia{dialogue_id}')
            season, episode = (int(x) for x in sorted(episodes)[0])
            segments, annotations = [], []
            for position, row in enumerate(rows):
                start, end = _seconds(row['StartTime']), _seconds(row['EndTime'])
                if start is None or end is None:
                    note('읽을 수 없는 시각', f'{name} dia{dialogue_id} utt{row["Utterance_ID"]}')
                    start = end = None
                segments.append(cs.segment('dialogue', row['Utterance'], speaker=row['Speaker'],
                                           start_sec=start, end_sec=end))
                annotations.append({'task': 'emotion', 'segment_index': position, 'label': row['Emotion']})
                annotations.append({'task': 'sentiment', 'segment_index': position, 'label': row['Sentiment']})
            key = f'{split}_dia{dialogue_id}'
            yield cs.record(
                'meld', key, split, 'dialogue', 'en', TITLE,
                cs.program(TITLE, season=season, episode=episode, genre=GENRE),
                segments, annotations, name, time_base='episode')
