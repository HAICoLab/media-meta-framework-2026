"""다루는 데이터셋의 목록. 실행(run_all.py)과 검증(verify_outputs.py)이 이 목록을 따른다.

형식(format)
  common  공통 레코드로 변환한다. handler는 adapters/의 어댑터이고 make_json_datasets.convert가 돌린다.
  native  공통 레코드에 맞지 않아 원본 필드를 유지한 정리본을 만든다. handler는 native/의 모듈이다.
언어는 handler.DATASET['language']에 있다. 출력 위치는 <출력 폴더>/<언어>/<형식>/<dataset_id>/ 이다.
"""
from collections import namedtuple

from adapters import aihub_asr, aihub_script_summary, meld, moviesum, tvqa
from native import aihub_video_context

Entry = namedtuple('Entry', 'handler format raw')       # raw: 원본 폴더(원본 루트 기준)

ENTRIES = [
    Entry(aihub_script_summary, 'common', 'aihub_591'),
    Entry(aihub_asr.V2021, 'common', 'aihub_463'),
    Entry(aihub_asr.V2022, 'common', 'aihub_71314'),
    Entry(aihub_video_context, 'native', 'aihub_71'),
    Entry(moviesum, 'common', 'moviesum'),
    Entry(tvqa, 'common', 'tvqa/extracted'),
    Entry(meld, 'common', 'meld'),
]
BY_ID = {entry.handler.DATASET['dataset_id']: entry for entry in ENTRIES}


def output_path(entry):
    """출력 루트 기준 상대 경로. 예: ko/common/aihub_script_summary"""
    card = entry.handler.DATASET
    return f'{card["language"]}/{entry.format}/{card["dataset_id"]}'
