# 3. 공개 데이터 정리

국내외 공개 데이터셋 7종을 받아 정제하고, 학습·평가에 쓸 수 있는 형식으로 변환합니다. 명령 하나로 테스트, 변환, 검증을 모두 돌립니다.

```bash
cd 3_public_data
./run_all.sh
```

## 한눈에 보는 구성

데이터셋을 먼저 **언어**로 나누고, 그 안에서 **형식**으로 나눕니다.

```text
공개 데이터셋 7종
├── 한국어 (ko)
│   ├── 공통 형식 (common)   글이 있어 공통 레코드로 변환
│   │   ├── aihub_script_summary       방송 대본 지문 + 요약
│   │   ├── aihub_broadcast_asr_2021   방송 음성 전사
│   │   └── aihub_broadcast_asr_2022   방송 음성 전사 + 의도·주제 요약
│   └── 별도 형식 (native)   글이 없어 원본 필드를 유지한 정리본
│       └── aihub_video_context        방송 영상의 객체·맥락 라벨
└── 영어 (en)
    └── 공통 형식 (common)
        ├── moviesum                   영화 시나리오 + 줄거리 요약
        ├── tvqa                       드라마 클립 자막 + 질의응답
        └── meld                       드라마 대화 + 감정·감성
```

- **공통 형식**은 "화자·시각이 붙은 글(본문) + 과제별 정답"을 담는 한 가지 레코드입니다. 여섯 데이터셋이 같은 필드를 씁니다.
- **별도 형식**은 공통 레코드에 맞지 않는 데이터를 위한 자리입니다. 원본의 필드를 그대로 두고 중복과 오류만 정리합니다.
- 한국어와 영어는 형식은 같지만 폴더를 나눕니다. 연계되는 프로그램이 없고 이용 조건이 다르기 때문입니다.

출력 폴더도 같은 순서입니다.

```text
data/output/
├── catalog.json                      전체 목록 (7종의 언어, 형식, 위치, 건수, 라이선스)
├── ko/common/<dataset_id>/           train·validation·test.jsonl, dataset.json, report.json
├── ko/native/aihub_video_context/    <분할>.objects.jsonl, <분할>.clips.jsonl, categories.json, dataset.json, report.json
└── en/common/<dataset_id>/           train·validation·test.jsonl, dataset.json, report.json
```

이 폴더에는 코드, 실행 스크립트, 문서가 있습니다. 원본 데이터와 변환 결과는 저장소에 넣지 않습니다.

## 문서

위에서 아래로 읽으면 됩니다.

| 순서 | 문서 | 내용 |
|---|---|---|
| 1 | 이 문서 | 무엇을 어떻게 나눴는지, 실행 방법, 결과 |
| 2 | [`docs/schema_overview.md`](docs/schema_overview.md) | 형식의 계층: 전체 목록 → 데이터셋 카드 → 레코드 → 본문·정답 |
| 3 | [`docs/common_schema.md`](docs/common_schema.md) | 공통 형식의 필드 전체, 정제 규칙, 데이터셋별 대응표 |
| 3 | [`docs/native_aihub_video_context.md`](docs/native_aihub_video_context.md) | 별도 형식의 필드와, 공통 형식으로 옮기지 않는 이유 |
| 참고 | [`docs/dataset_survey.md`](docs/dataset_survey.md) | 출처, 이용 조건, 원본 실측 결과, 받는 방법 |

## 형식의 계층

```text
1. 전체 목록        catalog.json                               데이터셋 7종이 어디에 어떤 형식으로 있는가
2. 데이터셋 카드    <언어>/<형식>/<dataset_id>/dataset.json    출처, 라이선스, 과제, 건수
                    + report.json                              정제에서 발견하고 처리한 것
3. 데이터 파일
   ├─ 공통 형식     <분할>.jsonl                               한 줄 = 콘텐츠 하나(레코드)
   │   4. 레코드    식별·분류   content_id, dataset_id, split, content_type, language, title, source
   │                프로그램    program { key, title, season, episode, air_date, broadcaster, genre }
   │                본문        segments[] { type, speaker, text, start_sec, end_sec }
   │                정답        annotations[] { task, … }
   │   5. 과제      summary / qa / emotion / sentiment / intent
   └─ 별도 형식     <분할>.objects.jsonl, <분할>.clips.jsonl, categories.json
```

1·2층은 일곱 데이터셋이 모두 같고, 3층부터 형식에 따라 갈립니다. 층별 설명은 `docs/schema_overview.md`에, 필드의 정의와 검증 규칙은 `common_schema.py`에 있습니다. 이 스키마는 ETRI 정규화 스키마를 받기 전의 제안안(v0.2)입니다.

## 실행

Python 3.11 이상이 필요하며 표준 라이브러리만 씁니다(3.15에서 테스트).

| 명령 | 하는 일 |
|---|---|
| `./run_all.sh` | 테스트 → 전체 변환 → 검증. 하나라도 실패하면 멈춤 |
| `python run_all.py` | 전체 변환과 `catalog.json` 작성 |
| `python run_all.py --only meld tvqa` | 일부만 변환 |
| `python verify_outputs.py` | 저장된 결과를 다시 읽어 검증 |
| `python -m unittest discover -s tests` | 작은 가짜 원본으로 코드 테스트 |

- 원본은 `data/raw/`에 있어야 합니다(아래 "원본 준비").
- 전체 변환은 네 개씩 동시에 돌리며(`--jobs`), 이 장비에서 변환은 약 1분, 검증은 약 2~3분 걸립니다.
- 스키마 위반이 있는 데이터셋은 기존 결과를 바꾸지 않고 실패로 끝납니다.

검증(`verify_outputs.py`)은 변환 코드와 따로, 저장된 파일을 다시 읽어 확인합니다.

- 모든 줄이 스키마를 통과하는지, 분할·언어가 폴더와 맞는지
- `content_id`가 전체에서 유일한지, 건수가 `dataset.json`·`report.json`·`catalog.json`과 같은지
- 원본 파일이 변환 때와 같은지(해시)
- AI Hub 공통 형식은 분할마다 200건을 원본에서 다시 읽어 본문이 같은지

## 원본 준비

원본은 제공처에서 직접 받아 `data/raw/` 아래에 둡니다. 데이터셋마다 제공처의 이용 조건을 따릅니다.

| 폴더 (`data/raw/`) | 제공처 | 둘 파일 |
|---|---|---|
| `aihub_591/` | [AI Hub 방송 콘텐츠 대본 요약 데이터](https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=591) | 라벨 zip `TL1.zip`, `VL1.zip` |
| `aihub_463/` | [AI Hub 방송 콘텐츠 대화체 음성인식 데이터](https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=463) | 라벨 zip `TL1~TL10.zip`, `VL1.zip` |
| `aihub_71314/` | [AI Hub 방송콘텐츠 대화체 음성인식 데이터](https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=71314) | 라벨 zip `TL_<분야>.zip`, `VL_<분야>.zip` 각 8개 |
| `aihub_71/` | [AI Hub 영상이해(맥락)기술을 위한 방송 영상 콘텐츠](https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=71) | 객체·맥락 라벨 zip. 경로에 `Training`, `Validation`이 들어가야 함 |
| `moviesum/` | [MovieSum](https://huggingface.co/datasets/rohitsaxena/MovieSum) | `train.jsonl`, `val.jsonl`, `test.jsonl` |
| `tvqa/extracted/` | [TVQA](https://github.com/jayleicn/TVQA) | `tvqa_qa_release.tar.gz`, `tvqa_subtitles.tar.gz`를 푼 폴더 |
| `meld/` | [MELD](https://github.com/declare-lab/MELD) | `train_sent_emo.csv`, `dev_sent_emo.csv`, `test_sent_emo.csv` |

- AI Hub는 로그인한 계정의 API 키와 데이터셋별 내려받기 승인이 필요합니다. 영상·음성 원본은 쓰지 않고 라벨 zip만 받습니다.
- AI Hub zip은 풀지 않고 읽으며, 폴더 아래 어디에 있든 파일 이름으로 찾습니다.
- AI Hub가 제공하는 `aihubshell`은 한글 이름의 조각 파일을 합치다가 빈 파일을 만들 수 있습니다. 받은 zip은 `unzip -t`로 확인합니다.

## 결과

| 언어 | 형식 | 데이터셋 | 단위 | train | validation | test | 정제에서 처리한 것 |
|---|---|---|---|---|---|---|---|
| ko | common | aihub_script_summary | 지문 | 84,357 | 9,999 | 0 | 번호가 같은 지문 8건 제외, 빈 줄 148개 제거 |
| ko | common | aihub_broadcast_asr_2021 | 음성 파일 | 16,325 | 2,127 | 0 | 전사가 같은 파일 3건 제외, 잘못된 방송일 7건 비움 |
| ko | common | aihub_broadcast_asr_2022 | 음성 파일 | 10,416 | 1,279 | 0 | 없음 |
| ko | native | aihub_video_context | 클립 / 프레임 | 196,362 / 311,240 | 24,621 / 38,826 | 없음 | 반복된 클립 601건·분할 간 겹친 클립 152건 제외, 잘못된 길이 102건 비움 |
| en | common | moviesum | 영화 | 1,797 | 200 | 200 | 본문·정답이 같은 레코드 3건 제외, 빈 본문 4,772개 제거 |
| en | common | tvqa | 클립 | 17,435 | 2,179 | 1,089 | 근거 구간 없는 문항 45개의 시각 비움, 문항 없는 자막 1,090개 제외 |
| en | common | meld | 대화 | 1,038 | 114 | 280 | 없음 |

AI Hub는 원본에 평가(test) 분할이 없습니다. 데이터셋별 자세한 처리 내역과 예시는 각 폴더의 `report.json`에 있습니다.

## 코드 구성

```text
3_public_data/
├── run_all.sh              테스트 → 변환 → 검증
├── run_all.py              전체 변환, catalog.json 작성
├── verify_outputs.py       결과 검증
├── datasets.py             데이터셋 목록 (형식, 원본 폴더)
├── make_json_datasets.py   공통 형식의 변환 흐름: 읽기 → 정제 → 중복 검출 → 검증 → 저장
├── common_schema.py        공통 레코드의 구성·정제·검증
├── adapters/               공통 형식용. 데이터셋별 원본 해석
│   ├── aihub.py                  AI Hub zip을 풀지 않고 읽는 도구
│   ├── aihub_script_summary.py   aihub_asr.py
│   └── moviesum.py   tvqa.py   meld.py
├── native/                 별도 형식용. 데이터셋별 정리와 검증
│   └── aihub_video_context.py
├── tests/
├── docs/
└── data/                   저장소에 넣지 않음 (raw: 원본, output: 결과)
```

## 데이터셋 추가

1. 글이 있으면 공통 형식입니다. `adapters/`에 `DATASET`(출처·라이선스·언어), `FILES`(분할과 원본 파일. 평가 분할을 먼저 둠), `read(raw_dir, note)`를 가진 모듈을 추가합니다.
2. 글이 없거나 공통 필드에 담을 수 없으면 별도 형식입니다. `native/`에 `DATASET`, `convert(raw_dir, output_dir)`, `verify(output_dir)`를 가진 모듈을 추가하고 `docs/`에 설명문을 씁니다.
3. `datasets.py`의 `ENTRIES`에 등록합니다. 언어는 `DATASET['language']`를 따라 폴더가 정해집니다.
4. 공통 형식에 새 본문 종류나 과제가 필요하면 `common_schema.py`와 `docs/common_schema.md`를 함께 고칩니다.
