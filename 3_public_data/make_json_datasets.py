"""공개 데이터셋 원본 하나를 공통 레코드 JSONL로 변환한다. 전체를 한 번에 돌리려면 run_all.py를 쓴다.

실행: python make_json_datasets.py moviesum data/raw/moviesum data/output/en/common/moviesum
원본 읽기(어댑터) → 정제 → 중복 검출 → 스키마 검증 → 분할별 JSONL·dataset.json·report.json 저장.
스키마 위반이 하나라도 있으면 JSONL을 바꾸지 않고 report.json만 남긴 채 실패로 끝난다.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common_schema as cs
import datasets

ADAPTERS = {name: entry.handler for name, entry in datasets.BY_ID.items() if entry.format == 'common'}
EXAMPLES = 20       # 문제 종류별로 report.json에 남기는 예시 수


class Notes:
    """문제 종류별 건수와 예시."""

    def __init__(self):
        self.count = Counter()
        self.examples = defaultdict(list)

    def __call__(self, kind, target, times=1):
        self.count[kind] += times
        if len(self.examples[kind]) < EXAMPLES:
            self.examples[kind].append(target)

    def as_dict(self):
        return {kind: {'count': n, 'examples': self.examples[kind]} for kind, n in sorted(self.count.items())}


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


def convert(adapter, raw_dir, output_dir):
    """변환 결과 요약(report)을 돌려준다. report['status']가 'passed'면 JSONL이 저장된 것이다."""
    raw_dir, output_dir = Path(raw_dir), Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    locate = getattr(adapter, 'locate', lambda folder, name: folder / name)   # 원본 파일을 찾는 방법
    notes, errors = Notes(), Notes()
    counts = {split: {'contents': 0, 'segments': 0, 'timed_segments': 0, 'annotations': Counter()}
              for split in cs.SPLITS}
    seen_ids, seen_bodies, by_external_id = set(), {}, defaultdict(list)
    writers = {split: open(output_dir / f'{split}.jsonl.tmp', 'w', encoding='utf-8') for split in cs.SPLITS}
    try:
        for rec in adapter.read(raw_dir, notes):
            content_id = rec['content_id']
            for kind, times in Counter(cs.clean_record(rec)).items():
                notes(kind, content_id, times)
            if content_id in seen_ids:
                notes('content_id 중복(뒤 레코드 제외)', content_id)
                continue
            seen_ids.add(content_id)
            digest = cs.body_hash(rec)
            if digest in seen_bodies:       # 어댑터가 평가 분할을 먼저 주므로 평가 쪽이 남는다
                notes('본문·정답이 같은 레코드(뒤 레코드 제외)', f'{content_id} = {seen_bodies[digest]}')
                continue
            if digest:
                seen_bodies[digest] = content_id
            problems = cs.validate_record(rec)
            if problems:
                for problem in problems:
                    errors(problem.split(':')[-1].strip(), content_id)
                continue
            for name, value in rec['external_ids'].items():
                if value and name != 'etri_content_id':
                    by_external_id[f'{name}={value}'].append([content_id, rec['split']])
            count = counts[rec['split']]
            count['contents'] += 1
            count['segments'] += len(rec['segments'])
            count['timed_segments'] += sum(s['start_sec'] is not None for s in rec['segments'])
            count['annotations'].update(a['task'] for a in rec['annotations'])
            writers[rec['split']].write(json.dumps(rec, ensure_ascii=False) + '\n')
    finally:
        for writer in writers.values():
            writer.close()

    # 같은 외부 ID를 가진 서로 다른 레코드: 지우지 않고 알린다(같은 작품의 다른 판본일 수 있음).
    shared = {key: items for key, items in by_external_id.items() if len(items) > 1}
    status = 'failed' if errors.count else 'passed'
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    report = {
        'dataset_id': adapter.DATASET['dataset_id'], 'format': 'common', 'schema_version': cs.SCHEMA_VERSION,
        'converted_at': now, 'status': status, 'counts': counts, 'issues': notes.as_dict(),
        'same_external_id': {
            'groups': len(shared),
            'across_splits': sum(len({split for _, split in items}) > 1 for items in shared.values()),
            'items': shared},
        'schema_errors': errors.as_dict(),
    }
    _save_json(report, output_dir / 'report.json')
    for split in cs.SPLITS:
        temporary = output_dir / f'{split}.jsonl.tmp'
        if status == 'passed':
            os.replace(temporary, output_dir / f'{split}.jsonl')
        else:
            temporary.unlink()
    if status == 'passed':
        _save_json({
            **adapter.DATASET, 'format': 'common', 'schema_version': cs.SCHEMA_VERSION, 'converted_at': now,
            'splits': {split: counts[split]['contents'] for split in cs.SPLITS},
            'raw_files': [{'file': name, 'split': split, 'bytes': locate(raw_dir, name).stat().st_size,
                           'sha256': _sha256(locate(raw_dir, name))} for split, name in adapter.FILES],
        }, output_dir / 'dataset.json')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', choices=sorted(ADAPTERS))
    parser.add_argument('raw_dir', type=Path)
    parser.add_argument('output_dir', type=Path)
    args = parser.parse_args()
    try:
        report = convert(ADAPTERS[args.dataset], args.raw_dir, args.output_dir)
    except OSError as error:
        print(json.dumps({'dataset': args.dataset, 'status': 'failed', 'error': str(error)}, ensure_ascii=False))
        raise SystemExit(1)
    print(json.dumps({
        'dataset': args.dataset, 'status': report['status'],
        'contents': {split: count['contents'] for split, count in report['counts'].items()},
        'issues': {kind: item['count'] for kind, item in report['issues'].items()},
        'same_external_id_groups': report['same_external_id']['groups'],
        'schema_errors': sum(item['count'] for item in report['schema_errors'].values()),
    }, ensure_ascii=False))
    raise SystemExit(int(report['status'] != 'passed'))


if __name__ == '__main__':
    main()
