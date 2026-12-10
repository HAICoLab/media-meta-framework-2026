"""AI Hub 영상이해(맥락)기술을 위한 방송 영상 콘텐츠(71): 원본 필드를 그대로 둔 정리본을 만든다.

글이 없는 영상 라벨이어서 공통 레코드로 옮기지 않는다(결과물 문서 native_aihub_video_context.md).
원본은 분류 항목마다 JSON이 하나씩 있어 같은 프레임·클립이 여러 파일에 반복된다. 여기서는 필드 이름과
값을 바꾸지 않고, 한 줄에 프레임 하나 또는 클립 하나가 오도록 모으면서 중복과 오류만 정리한다.

원본: 학습·검증 폴더마다 객체 zip과 맥락 zip
  객체 {annotation: {frames: [{filepath, objects: [{category_id, bbox}]}]}, categories}
  맥락 {annotation: {clips: [{filepath, category_id, length_sec, frames}]}, context_categories, object_categories}
출력: <분할>.objects.jsonl, <분할>.clips.jsonl, categories.json, dataset.json, report.json
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import unicodedata

from adapters.aihub import json_members

DATASET = {
    'dataset_id': 'aihub_video_context',
    'name': 'AI Hub 영상이해(맥락)기술을 위한 방송 영상 콘텐츠',
    'source_url': 'https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=71',
    'license': 'AI Hub 이용정책',
    'commercial_use': '영리 목적 연구·개발 가능. 제3자 제공 금지, 국외 반출은 별도 합의',
    'language': 'ko',
    'content_kind': '방송 영상의 객체·맥락 라벨(영상과 프레임은 받지 않음)',
    'modalities': ['video_label'],
    'tasks': ['object_detection', 'video_classification'],
    'has_time_info': False,
    'citation': '한국지능정보사회진흥원 AI Hub, 영상이해(맥락)기술을 위한 방송 영상 콘텐츠(2020, 주관 줌인터넷)',
}

SPLITS = ('validation', 'train')        # 검증 분할을 먼저 읽어, 겹치는 클립은 검증 쪽을 남긴다
KINDS = ('objects', 'clips')
EXAMPLES = 20
_PATH = re.compile(r'^/\w+/program-\d+/video-\d+/[\w-]+\.(png|mp4)$')


def find_zips(raw_dir):
    """{(분할, 종류): zip 경로}. 학습·검증 폴더의 zip 이름이 같아 폴더 이름으로 분할을 가린다."""
    found = {}
    for path in sorted(Path(raw_dir).rglob('*.zip')):
        text = unicodedata.normalize('NFC', str(path.relative_to(raw_dir)))
        split = 'train' if 'Training' in text else 'validation' if 'Validation' in text else None
        name = text.rsplit('/', 1)[-1]
        kind = 'objects' if '객체' in name else 'clips' if '맥락' in name else None
        if split and kind:
            if (split, kind) in found:
                raise FileNotFoundError(f'{raw_dir}: {split} {kind} zip이 여럿 있음')
            found[split, kind] = path
    missing = [f'{split} {kind}' for split in SPLITS for kind in KINDS if (split, kind) not in found]
    if missing:
        raise FileNotFoundError(f'{raw_dir}: zip 없음: {", ".join(missing)}')
    return found


class _Notes:
    def __init__(self):
        self.count, self.examples = Counter(), defaultdict(list)

    def __call__(self, kind, target):
        self.count[kind] += 1
        if len(self.examples[kind]) < EXAMPLES:
            self.examples[kind].append(target)

    def as_dict(self):
        return {kind: {'count': n, 'examples': self.examples[kind]} for kind, n in sorted(self.count.items())}


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode('utf-8')).digest()


def _check_objects(objects, object_ids, where, note):
    for item in objects:
        if item['category_id'] not in object_ids:
            note('분류표에 없는 객체 분류', where)
        box = item['bbox']
        if len(box) != 4 or min(box) < 0 or box[2] <= 0 or box[3] <= 0:
            note('의심스러운 객체 위치(남김)', where)


def _same_table(table, seen, name, where, note):
    if seen.setdefault(name, table) != table:
        note('파일마다 다른 분류표', where)


def convert(raw_dir, output_dir):
    """정리본을 쓰고 report를 돌려준다. report['status']가 'passed'면 저장된 것이다."""
    raw_dir, output_dir = Path(raw_dir), Path(output_dir)
    zips = find_zips(raw_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    note, tables = _Notes(), {}
    counts = {split: {'frames': 0, 'objects': 0, 'clips': 0, 'clip_seconds': 0, 'clip_frames': 0} for split in SPLITS}
    seen_frames, seen_clips = {}, {}        # filepath → (분할, 내용 해시 또는 분류)
    names = [f'{split}.{kind}.jsonl' for split in SPLITS for kind in KINDS]
    writers = {name: open(output_dir / (name + '.tmp'), 'w', encoding='utf-8') for name in names}
    try:
        for split in SPLITS:
            count = counts[split]
            for member, data in json_members(zips[split, 'objects']):
                _same_table(data['categories'], tables, 'object_categories', member, note)
                object_ids = {item['id'] for item in tables['object_categories']}
                for frame in data['annotation']['frames']:
                    path = frame['filepath']
                    if path in seen_frames:        # 객체 종류별 파일마다 같은 프레임이 반복된다
                        if seen_frames[path] != _digest(frame['objects']):
                            note('같은 프레임인데 객체 목록이 다름(앞의 것을 남김)', path)
                        continue
                    seen_frames[path] = _digest(frame['objects'])
                    if not _PATH.match(path):
                        note('형식이 다른 경로(남김)', path)
                    _check_objects(frame['objects'], object_ids, path, note)
                    count['frames'] += 1
                    count['objects'] += len(frame['objects'])
                    writers[f'{split}.objects.jsonl'].write(json.dumps(
                        {'filepath': path, 'objects': frame['objects']}, ensure_ascii=False) + '\n')
            for member, data in json_members(zips[split, 'clips']):
                _same_table(data['context_categories'], tables, 'context_categories', member, note)
                _same_table(data['object_categories'], tables, 'object_categories', member, note)
                context_ids = {item['id'] for item in tables['context_categories']}
                object_ids = {item['id'] for item in tables['object_categories']}
                for clip in data['annotation']['clips']:
                    path = clip['filepath']
                    if path in seen_clips:
                        first_split, first_category = seen_clips[path]
                        if first_split != split:
                            note('검증 분할에도 있는 클립(학습에서 제외)', path)
                        elif first_category != clip['category_id']:
                            note('같은 클립인데 분류가 다름(앞의 것을 남김)', path)
                        else:
                            note('두 번 나온 클립(뒤의 것 제외)', path)
                        continue
                    seen_clips[path] = (split, clip['category_id'])
                    if not _PATH.match(path):
                        note('형식이 다른 경로(남김)', path)
                    if clip['category_id'] not in context_ids:
                        note('분류표에 없는 맥락 분류', path)
                    length = clip.get('length_sec')
                    if isinstance(length, bool) or not isinstance(length, (int, float)) or length <= 0:
                        note('잘못된 클립 길이(비움)', f'{path}: {length!r}')
                        length = None
                    for frame in clip['frames']:
                        _check_objects(frame['objects'], object_ids, frame['filepath'], note)
                    count['clips'] += 1
                    count['clip_seconds'] += length or 0
                    count['clip_frames'] += len(clip['frames'])
                    writers[f'{split}.clips.jsonl'].write(json.dumps(
                        {'filepath': path, 'category_id': clip['category_id'], 'length_sec': length,
                         'frames': clip['frames']}, ensure_ascii=False) + '\n')
    finally:
        for writer in writers.values():
            writer.close()

    errors = {kind: item for kind, item in note.as_dict().items() if kind in ('분류표에 없는 객체 분류', '분류표에 없는 맥락 분류', '파일마다 다른 분류표')}
    status = 'failed' if errors else 'passed'
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    report = {'dataset_id': DATASET['dataset_id'], 'format': 'native', 'converted_at': now, 'status': status,
              'counts': counts, 'issues': {k: v for k, v in note.as_dict().items() if k not in errors},
              'schema_errors': errors}
    _save_json(report, output_dir / 'report.json')
    for name in names:
        temporary = output_dir / (name + '.tmp')
        if status == 'passed':
            os.replace(temporary, output_dir / name)
        else:
            temporary.unlink()
    if status == 'passed':
        _save_json(tables, output_dir / 'categories.json')
        _save_json({
            **DATASET, 'format': 'native', 'converted_at': now,
            'splits': {split: {'frames': counts[split]['frames'], 'clips': counts[split]['clips']} for split in SPLITS},
            'files': names + ['categories.json'],
            'raw_files': [{'file': unicodedata.normalize('NFC', str(path.relative_to(raw_dir))), 'split': split,
                           'bytes': path.stat().st_size, 'sha256': _sha256(path)}
                          for (split, _), path in sorted(zips.items())],
        }, output_dir / 'dataset.json')
    return report


def verify(output_dir):
    """저장된 정리본을 다시 읽어 형식·건수·중복을 확인한다. 문제 목록을 돌려준다(빈 목록이면 통과)."""
    output_dir, problems = Path(output_dir), []
    report = json.loads((output_dir / 'report.json').read_text(encoding='utf-8'))
    tables = json.loads((output_dir / 'categories.json').read_text(encoding='utf-8'))
    object_ids = {item['id'] for item in tables['object_categories']}
    context_ids = {item['id'] for item in tables['context_categories']}
    if not all(list(item) == ['id', 'L1', 'L2', 'L3'] for item in tables['context_categories']):
        problems.append('categories.json: 맥락 분류표의 필드가 다름')

    def objects_ok(objects):
        return all(list(item) == ['category_id', 'bbox'] and item['category_id'] in object_ids
                   and len(item['bbox']) == 4 for item in objects)

    seen = {'objects': set(), 'clips': set()}
    for split in SPLITS:
        measured = Counter()
        with open(output_dir / f'{split}.objects.jsonl', encoding='utf-8') as lines:
            for number, line in enumerate(lines, 1):
                row = json.loads(line)
                if list(row) != ['filepath', 'objects'] or not objects_ok(row['objects']):
                    problems.append(f'{split}.objects.jsonl {number}행: 형식이 다름')
                if row['filepath'] in seen['objects']:
                    problems.append(f'{split}.objects.jsonl {number}행: 프레임 중복 {row["filepath"]}')
                seen['objects'].add(row['filepath'])
                measured['frames'] += 1
                measured['objects'] += len(row['objects'])
        with open(output_dir / f'{split}.clips.jsonl', encoding='utf-8') as lines:
            for number, line in enumerate(lines, 1):
                row = json.loads(line)
                length = row.get('length_sec')
                if (list(row) != ['filepath', 'category_id', 'length_sec', 'frames'] or row['category_id'] not in context_ids
                        or not (length is None or length > 0)
                        or not all(list(f) == ['filepath', 'objects'] and objects_ok(f['objects']) for f in row['frames'])):
                    problems.append(f'{split}.clips.jsonl {number}행: 형식이 다름')
                if row['filepath'] in seen['clips']:
                    problems.append(f'{split}.clips.jsonl {number}행: 클립 중복 {row["filepath"]}')
                seen['clips'].add(row['filepath'])
                measured['clips'] += 1
                measured['clip_seconds'] += length or 0
                measured['clip_frames'] += len(row['frames'])
        expected = report['counts'][split]
        if {key: measured[key] for key in expected} != expected:
            problems.append(f'{split}: 건수가 report.json과 다름')
    return problems[:50]


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _save_json(value, path):
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(temporary, path)
