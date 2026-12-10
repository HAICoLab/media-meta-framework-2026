"""변환 결과를 다시 읽어, 변환 코드와 따로 확인한다.

실행: python verify_outputs.py                 data/output 전체
      python verify_outputs.py --no-hash       원본 해시 대조를 건너뜀(빠름)
확인하는 것
  1. catalog.json이 목록(datasets.py)과 같고, 폴더가 <언어>/<형식>/<dataset_id>/ 구성인지
  2. 공통 형식: 모든 줄이 스키마를 통과하는지, 분할·언어·dataset_id가 폴더와 맞는지,
     content_id가 전체에서 유일한지, 건수가 dataset.json·report.json과 같은지
  3. 별도 형식: 그 모듈의 verify()
  4. dataset.json에 적힌 원본 파일의 크기·해시가 지금 원본과 같은지
  5. 원본 대조: 어댑터가 trace()를 주면 분할마다 표본을 원본에서 다시 읽어 본문을 비교
문제가 하나라도 있으면 종료 코드 1로 끝난다.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common_schema as cs
import datasets

MAX_PROBLEMS = 20       # 데이터셋마다 보여 주는 문제 수


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _locate(entry, raw_dir, name):
    return getattr(entry.handler, 'locate', lambda folder, file: folder / file)(raw_dir, name)


def verify_common(entry, folder, raw_dir, seen_ids, trace_count, rng):
    card, problems, summary = entry.handler.DATASET, [], {}
    stored = json.loads((folder / 'dataset.json').read_text(encoding='utf-8'))
    report = json.loads((folder / 'report.json').read_text(encoding='utf-8'))
    if stored['schema_version'] != cs.SCHEMA_VERSION:
        problems.append(f'schema_version이 {stored["schema_version"]} (지금 {cs.SCHEMA_VERSION})')
    for split in cs.SPLITS:
        measured, annotations, sample = Counter(), Counter(), []
        with open(folder / f'{split}.jsonl', encoding='utf-8') as lines:
            for number, line in enumerate(lines, 1):
                rec, where = json.loads(line), f'{split}.jsonl {number}행'
                for error in cs.validate_record(rec):
                    problems.append(f'{where}: {error}')
                if (rec['split'], rec['dataset_id'], rec['language']) != (split, card['dataset_id'], card['language']):
                    problems.append(f'{where}: 분할·dataset_id·언어가 폴더와 다름')
                if rec['content_id'] in seen_ids:
                    problems.append(f'{where}: content_id 중복 {rec["content_id"]}')
                seen_ids.add(rec['content_id'])
                measured['contents'] += 1
                measured['segments'] += len(rec['segments'])
                measured['timed_segments'] += sum(seg['start_sec'] is not None for seg in rec['segments'])
                annotations.update(ann['task'] for ann in rec['annotations'])
                if trace_count and hasattr(entry.handler, 'trace'):       # 저수지 표본
                    if len(sample) < trace_count:
                        sample.append(rec)
                    elif rng.randrange(number) < trace_count:
                        sample[rng.randrange(trace_count)] = rec
        expected = report['counts'][split]
        if {**{k: 0 for k in ('contents', 'segments', 'timed_segments')}, **measured} != {k: expected[k] for k in ('contents', 'segments', 'timed_segments')} \
                or dict(annotations) != expected['annotations']:
            problems.append(f'{split}: 건수가 report.json과 다름')
        if stored['splits'][split] != measured['contents']:
            problems.append(f'{split}: 건수가 dataset.json과 다름')
        for rec in sample:
            difference = entry.handler.trace(raw_dir, rec)
            if difference:
                problems.append(f'{rec["content_id"]}: {difference}')
        summary[split] = measured['contents']
        summary['traced'] = summary.get('traced', 0) + len(sample)
    return problems, summary, stored


def verify_native(entry, folder):
    stored = json.loads((folder / 'dataset.json').read_text(encoding='utf-8'))
    return entry.handler.verify(folder), stored['splits'], stored


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--raw', type=Path, default=HERE / 'data/raw')
    parser.add_argument('--out', type=Path, default=HERE / 'data/output')
    parser.add_argument('--no-hash', action='store_true', help='원본 파일 해시 대조를 건너뜀')
    parser.add_argument('--trace', type=int, default=200, help='분할마다 원본과 대조할 표본 수 (기본: 200, 0이면 끔)')
    args = parser.parse_args()
    rng, seen_ids, failed = random.Random(0), set(), False

    catalog_path = args.out / 'catalog.json'
    catalog = json.loads(catalog_path.read_text(encoding='utf-8')) if catalog_path.is_file() else {'datasets': []}
    listed = {item['dataset_id']: item for item in catalog['datasets']}
    if sorted(listed) != sorted(datasets.BY_ID):
        print(json.dumps({'catalog': 'failed', 'problem': 'catalog.json의 데이터셋이 목록과 다름'}, ensure_ascii=False))
        failed = True

    for entry in datasets.ENTRIES:
        card, path = entry.handler.DATASET, datasets.output_path(entry)
        folder, raw_dir = args.out / path, args.raw / entry.raw
        try:
            if entry.format == 'common':
                problems, summary, stored = verify_common(entry, folder, raw_dir, seen_ids, args.trace, rng)
            else:
                problems, summary, stored = verify_native(entry, folder)
            item = listed.get(card['dataset_id'], {})
            if (item.get('path'), item.get('language'), item.get('format'), item.get('status')) != (path, card['language'], entry.format, 'passed'):
                problems.append('catalog.json의 경로·언어·형식·상태가 다름')
            elif item.get('splits') != stored['splits']:
                problems.append('catalog.json의 건수가 dataset.json과 다름')
            if (stored['language'], stored['format']) != (card['language'], entry.format):
                problems.append('dataset.json의 언어·형식이 폴더와 다름')
            for raw in stored['raw_files']:
                source = (raw_dir / raw['file']) if entry.format == 'native' else _locate(entry, raw_dir, raw['file'])
                if source.stat().st_size != raw['bytes'] or (not args.no_hash and _sha256(source) != raw['sha256']):
                    problems.append(f'원본이 변환 때와 다름: {raw["file"]}')
        except (OSError, KeyError, ValueError) as error:
            problems, summary = [f'{type(error).__name__}: {error}'], {}
        failed = failed or bool(problems)
        print(json.dumps({'path': path, 'status': 'failed' if problems else 'passed', **summary,
                          'problems': len(problems), 'examples': problems[:MAX_PROBLEMS]}, ensure_ascii=False))
    print(json.dumps({'verified': len(datasets.ENTRIES), 'status': 'failed' if failed else 'passed',
                      'unique_content_ids': len(seen_ids)}, ensure_ascii=False))
    raise SystemExit(int(failed))


if __name__ == '__main__':
    main()
