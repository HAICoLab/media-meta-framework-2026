"""목록(datasets.py)의 데이터셋을 모두 변환하고 전체 목록(catalog.json)을 만든다.

실행: python run_all.py                       전부
      python run_all.py --only meld tvqa      일부만 (catalog.json은 출력 폴더에 있는 것을 모두 담는다)
출력: <출력 폴더>/<언어>/<형식>/<dataset_id>/  예: data/output/ko/common/aihub_script_summary/
      <출력 폴더>/catalog.json
하나라도 실패하면 종료 코드 1로 끝난다.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import datasets
import make_json_datasets as flow


def run_one(dataset_id, raw_root, output_root):
    """데이터셋 하나를 변환한다. 다른 프로세스에서 불리므로 인자와 결과는 단순한 값이다."""
    entry = datasets.BY_ID[dataset_id]
    raw_dir, output_dir = Path(raw_root) / entry.raw, Path(output_root) / datasets.output_path(entry)
    started = time.time()
    try:
        if not raw_dir.is_dir():
            raise FileNotFoundError(f'원본 폴더 없음: {raw_dir}')
        if entry.format == 'common':
            report = flow.convert(entry.handler, raw_dir, output_dir)
        else:
            report = entry.handler.convert(raw_dir, output_dir)
        result = {'status': report['status'], 'issues': {kind: item['count'] for kind, item in report['issues'].items()},
                  'schema_errors': sum(item['count'] for item in report['schema_errors'].values())}
    except (OSError, KeyError, ValueError) as error:
        result = {'status': 'failed', 'error': f'{type(error).__name__}: {error}'}
    return {'dataset_id': dataset_id, 'seconds': round(time.time() - started, 1), **result}


def build_catalog(output_root):
    """출력 폴더에 저장된 dataset.json을 모아 catalog.json을 쓴다. 변환되지 않은 것은 status가 missing이다."""
    output_root, items = Path(output_root), []
    for entry in datasets.ENTRIES:
        card, path = entry.handler.DATASET, datasets.output_path(entry)
        item = {'dataset_id': card['dataset_id'], 'name': card['name'], 'language': card['language'],
                'format': entry.format, 'path': path, 'status': 'missing'}
        saved, report = output_root / path / 'dataset.json', output_root / path / 'report.json'
        if saved.is_file() and report.is_file() and json.loads(report.read_text(encoding='utf-8'))['status'] == 'passed':
            stored = json.loads(saved.read_text(encoding='utf-8'))
            item.update(status='passed', tasks=stored['tasks'], license=stored['license'],
                        commercial_use=stored['commercial_use'], has_time_info=stored['has_time_info'],
                        splits=stored['splits'], converted_at=stored['converted_at'])
        items.append(item)
    catalog = {'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
               'layout': '<language>/<format>/<dataset_id>/', 'datasets': items}
    temporary = output_root / 'catalog.json.tmp'
    temporary.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(temporary, output_root / 'catalog.json')
    return catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--raw', type=Path, default=HERE / 'data/raw', help='원본 루트 (기본: data/raw)')
    parser.add_argument('--out', type=Path, default=HERE / 'data/output', help='출력 루트 (기본: data/output)')
    parser.add_argument('--only', nargs='+', choices=sorted(datasets.BY_ID), metavar='DATASET', help='일부만 변환')
    parser.add_argument('--jobs', type=int, default=min(4, os.cpu_count() or 1), help='동시에 돌릴 수 (기본: 4)')
    args = parser.parse_args()
    chosen = args.only or [entry.handler.DATASET['dataset_id'] for entry in datasets.ENTRIES]
    args.out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        results = list(pool.map(run_one, chosen, [str(args.raw)] * len(chosen), [str(args.out)] * len(chosen)))
    for result in results:
        print(json.dumps({'path': datasets.output_path(datasets.BY_ID[result['dataset_id']]), **result}, ensure_ascii=False))
    catalog = build_catalog(args.out)
    missing = [item['dataset_id'] for item in catalog['datasets'] if item['status'] != 'passed']
    print(json.dumps({'catalog': str(args.out / 'catalog.json'), 'passed': len(catalog['datasets']) - len(missing),
                      'missing': missing}, ensure_ascii=False))
    raise SystemExit(int(any(result['status'] != 'passed' for result in results)))


if __name__ == '__main__':
    main()
