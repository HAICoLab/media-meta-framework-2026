# 공통 형식 상세 (스키마 초안 v0.2)

공통 형식(`common`)의 필드 전체, 정제 규칙, 데이터셋별 대응표입니다. 전체 구성에서 이 형식이 어디에 놓이는지는 [`schema_overview.md`](schema_overview.md)를 먼저 보십시오.

공개 데이터셋을 하나의 형식으로 담기 위한 레코드 규격 초안입니다. ETRI 정규화 스키마와 콘텐츠 ID 체계를 받기 전에 우리가 먼저 제안하는 안이며, 규격이 정해지면 이 문서와 `common_schema.py`를 함께 고칩니다.

구현은 `common_schema.py`(레코드 구성·정제·검증)에 있고, 이 문서의 필드 표는 그 코드의 검증 규칙과 같습니다.

v0.2는 한국어 데이터셋(AI Hub)을 담기 위해 v0.1에 방송일·방송사(`program.air_date`, `broadcaster`), 요약의 종류와 위치(`kind`, `segment_index`), 의도 과제(`intent`), 녹음 파일 단위(`recording`)를 더한 것입니다. AI Hub 영상이해 데이터는 이 형식으로 옮기지 않았으며, 이유는 [`native_aihub_video_context.md`](native_aihub_video_context.md)에 있습니다.

## 설계 기준

- **레코드 하나 = 분할이 정해지는 최소 콘텐츠 단위**입니다. 영화 한 편(MovieSum), 클립 하나(TVQA), 대화 하나(MELD), 지문 하나(AI Hub 대본 요약), 음성 파일 하나(AI Hub 음성인식)가 각각 한 줄이 됩니다. 학습·검증·평가 분할이 레코드 단위로 겹치지 않습니다.
- **본문과 정답을 나눕니다.** 대사·지문·자막처럼 순서가 있는 본문은 `segments`에, 요약·질의응답·감정처럼 과제마다 다른 정답은 `annotations`에 둡니다. 새 데이터셋은 본문 형식을 그대로 쓰고 과제 종류만 추가하면 됩니다.
- **시간 정보는 있으면 채우고 없으면 `null`입니다.** 시각의 기준(클립 시작, 회차 시작, 음성 파일 시작)은 `time_base`에 적습니다.
- **프로그램·회차를 정규화한 키로 둡니다.** `program.key`, `season`, `episode`, `air_date`로 데이터셋 간, 그리고 웹 비정형 데이터셋과 같은 프로그램·회차를 연결합니다.
- **ETRI 콘텐츠 ID 자리를 비워 둡니다.** `external_ids.etri_content_id`는 지금 모두 `null`이며, ID 체계가 정해지면 채웁니다.
- **출처·라이선스·유형·장르는 데이터셋 단위**로 `dataset.json`에 적습니다. 장르는 프로그램마다 다를 수 있어 레코드의 `program.genre`에도 둡니다.

## 출력 구성

데이터셋마다 폴더 하나를 만들며, 언어(`ko`, `en`)별로 나눕니다.

```text
data/output/<언어>/common/<dataset_id>/      # 예: data/output/ko/common/aihub_script_summary/
├── train.jsonl          # 레코드 한 줄에 하나 (UTF-8)
├── validation.jsonl
├── test.jsonl
├── dataset.json         # 데이터셋 메타데이터: 출처, 라이선스, 유형, 과제, 분할별 건수, 원본 파일 해시
└── report.json          # 정제·검증 결과: 분할별 건수, 발견한 문제와 예시, 중복, 스키마 위반
```

## 레코드 필드

| 필드 | 형식 | 설명 |
|---|---|---|
| `schema_version` | 문자열 | 스키마 판. 지금은 `"0.2"` |
| `content_id` | 문자열 | `<dataset_id>:<원본 키>`. 전체에서 유일 |
| `dataset_id` | 문자열 | `moviesum`, `tvqa`, `meld`, `aihub_script_summary`, `aihub_broadcast_asr_2021`, `aihub_broadcast_asr_2022` |
| `split` | 문자열 | `train`, `validation`, `test`. 원본의 분할을 그대로 따름. AI Hub는 원본에 `test`가 없어 `test.jsonl`이 비어 있음 |
| `content_type` | 문자열 | `movie`, `episode`, `clip`, `dialogue`, `passage`(대본 지문), `recording`(음성 파일) |
| `language` | 문자열 | 언어 코드(`en`, `ko`) |
| `title` | 문자열 | 작품 또는 프로그램 제목 |
| `program` | 객체 | 아래 표 |
| `external_ids` | 객체 | `etri_content_id`(항상 있음, 지금은 `null`)와 원본이 주는 외부 ID(`imdb_id` 등) |
| `time_base` | 문자열 또는 `null` | 시각의 기준. `clip`(클립 시작), `episode`(회차 시작), `recording`(음성 파일 시작), 시간 정보가 없으면 `null` |
| `segments` | 배열 | 순서가 있는 본문. 아래 표 |
| `annotations` | 배열 | 과제별 정답. 아래 표 |
| `source` | 객체 | `file`(원본 파일), `key`(원본에서 이 레코드를 찾는 키) |

### `program`

| 필드 | 형식 | 설명 |
|---|---|---|
| `key` | 문자열 | 연계용 키. 제목을 소문자로 바꾸고 영숫자·한글 외 문자를 `_`로 바꾼 값. 영화는 뒤에 `_연도`를 붙임 (`friends`, `the_boondock_saints_1999`, `걸어서세계속으로`) |
| `title` | 문자열 | 공식 제목 |
| `season`, `episode` | 정수 또는 `null` | 시즌, 회차 |
| `episode_end` | 정수 또는 `null` | 두 회차를 묶은 방송분의 마지막 회차(예: 24~25회면 `episode` 24, `episode_end` 25) |
| `year` | 정수 또는 `null` | 개봉·방영 연도 |
| `air_date` | 문자열 또는 `null` | 방송일 `YYYY-MM-DD`. 회차 번호가 없는 방송분을 가리는 데 씀 |
| `broadcaster` | 문자열 또는 `null` | 방송사 (`KBS`, `EBS`) |
| `genre` | 문자열 배열 | 장르. 모르면 빈 배열 |

### `segments[]`

| 필드 | 형식 | 설명 |
|---|---|---|
| `index` | 정수 | 0부터 시작하는 순번 |
| `type` | 문자열 | `scene_heading`(장면 머리말), `description`(지문), `parenthetical`(대사 앞 괄호 지시), `dialogue`(대사·자막·발화) |
| `speaker` | 문자열 또는 `null` | 화자. 원본에 없으면 `null` |
| `text` | 문자열 | 본문. 비어 있을 수 없음 |
| `start_sec`, `end_sec` | 실수 또는 `null` | `time_base` 기준 시작·끝 초. 둘 다 있거나 둘 다 `null` |
| `scene_index` | 정수 또는 `null` | 장면 번호. 장면 구분이 없으면 `null` |

### `annotations[]`

모든 정답은 `task`를 가지며, 나머지 필드는 과제마다 정해져 있습니다.

| `task` | 필드 | 설명 |
|---|---|---|
| `summary` | `kind`, `segment_index`, `text` | 요약. `kind`는 `full`(전체 줄거리), `one_sentence`(한 문장), `three_sentences`(세 문장), `twenty_percent`(분량 20%), `topic`(주제 구간). `segment_index`는 레코드 전체의 요약이면 `null`, `topic`이면 그 구간의 마지막 본문 |
| `qa` | `source_id`, `question`, `choices`, `answer_index`, `start_sec`, `end_sec` | 선다형 문항. `answer_index`는 `choices`의 위치이며 정답이 공개되지 않은 문항은 `null`. 시각은 근거 구간 |
| `emotion` | `segment_index`, `label` | 본문 하나의 감정 라벨 |
| `sentiment` | `segment_index`, `label` | 본문 하나의 긍정·부정 라벨 |
| `intent` | `segment_index`, `label` | 본문 하나의 발화 의도(`단순 진술`, `주장` 등). 한 본문에 여러 개일 수 있음 |

## 정제 규칙

모든 데이터셋에 같은 규칙을 적용합니다(`common_schema.clean_record`, `make_json_datasets.convert`).

| 대상 | 처리 |
|---|---|
| 글자 표기 | 유니코드 NFC, 제어 문자·폭 없는 공백 제거, 연속 공백·줄바꿈을 공백 하나로 |
| 빈 본문 | 제거하고 순번을 다시 매김. 그 본문을 가리키던 정답도 함께 제거 |
| 시간 구간 | 한쪽만 있거나, 음수이거나, 끝이 시작보다 앞서면 둘 다 `null` |
| `content_id` 중복 | 뒤에 나온 레코드 제외 |
| 본문·정답이 모두 같은 레코드 | 뒤에 나온 레코드 제외. 평가 분할(test → validation → train 순)을 먼저 읽으므로 평가 쪽이 남음 |
| 같은 외부 ID를 가진 서로 다른 레코드 | 지우지 않고 `report.json`의 `same_external_id`에 기록. 분할을 넘나드는 건수를 따로 셈 |

스키마 위반이 하나라도 있으면 JSONL을 바꾸지 않고 `report.json`의 `schema_errors`에 남긴 뒤 실패로 끝냅니다.

## 데이터셋별 대응

### MovieSum (`adapters/moviesum.py`)

원본은 `train/val/test.jsonl`이며 한 줄이 영화 한 편입니다.

| 원본 | 공통 레코드 |
|---|---|
| 파일 이름 `val.jsonl` | `split` = `validation` |
| `movie_name` (`"8MM_1999"`) | `content_id` = `moviesum:8MM_1999`, `title` = `8MM`, `program.year` = 1999 |
| `imdb_id` | `external_ids.imdb_id` |
| `script`의 `<scene>` 순서 | `segments[].scene_index` |
| `<stage_direction>` | `type` = `scene_heading` |
| `<scene_description>` | `type` = `description` |
| `<character>` | 뒤따르는 `parenthetical`·`dialogue`의 `speaker`. 지문이 나오면 화자를 끊음 |
| `<parenthetical>` | `type` = `parenthetical` |
| `<dialogue>` | `type` = `dialogue` |
| `summary` | `annotations` = `[{task: summary, kind: full, segment_index: null, text}]` |

- 원본의 토큰화 표기 `-LRB-`, `-RRB-` 등은 괄호로 되돌립니다. 띄어 쓴 문장부호(`sits .`)는 원본 그대로 둡니다.
- 시간 정보가 없어 `time_base`와 모든 시각이 `null`입니다.

### TVQA (`adapters/tvqa.py`)

원본은 문항 파일(`tvqa_{train,val,test_public}.jsonl`)과 클립별 자막(`<vid_name>.srt`)입니다. 클립 하나에 문항이 평균 7개 달려 있어, 클립을 레코드로 삼고 문항을 정답으로 넣습니다.

| 원본 | 공통 레코드 |
|---|---|
| 파일 이름 `val`, `test_public` | `split` = `validation`, `test` |
| `vid_name` (`friends_s06e24-25_seg02_clip_01`) | `content_id`, `program.season` 6, `episode` 24, `episode_end` 25 |
| `vid_name` 앞머리 (`friends`, `met`, `house`, `grey`, `castle`, 없음) | `title`, `program.key`, `program.genre`. 앞머리가 없으면 The Big Bang Theory |
| 자막 블록의 시각 | `segments[].start_sec`, `end_sec` (`time_base` = `clip`) |
| 자막 본문 앞의 `(화자:)` | `speaker`. 한 블록에 화자가 여럿이면 화자별로 나누고 같은 시각을 줌 |
| `qid` | `annotations[].source_id` |
| `q`, `a0`~`a4`, `answer_idx` | `question`, `choices`, `answer_index` |
| `ts` (`"76.01-84.2"`) | `annotations[].start_sec`, `end_sec`. `"NaN-NaN"`은 `null` |

- `test_public`은 정답이 공개되지 않아 `answer_index`가 `null`입니다.
- 문항이 없는 자막 1,090개는 변환에서 제외하고 `report.json`에 기록합니다.
- 영상 프레임은 별도 신청이 필요해 다루지 않습니다.

### MELD (`adapters/meld.py`)

원본은 `{train,dev,test}_sent_emo.csv`이며 한 줄이 발화 하나입니다. `Dialogue_ID`로 묶어 대화를 레코드로 삼습니다.

| 원본 | 공통 레코드 |
|---|---|
| 파일 이름 `dev` | `split` = `validation` |
| `Dialogue_ID` (분할 안에서만 유일) | `content_id` = `meld:<split>_dia<번호>` |
| `Season`, `Episode` | `program.season`, `episode` (`title` = `Friends`) |
| `Utterance_ID` 순서 | `segments[].index` (원본 번호에 빈 곳이 있어 다시 매김) |
| `Utterance`, `Speaker` | `text`, `speaker` |
| `StartTime`, `EndTime` (`00:16:16,059`) | `start_sec` 976.059, `end_sec` (`time_base` = `episode`) |
| `Emotion` | `annotations` = `{task: emotion, segment_index, label}` |
| `Sentiment` | `annotations` = `{task: sentiment, segment_index, label}` |

- 발화 영상(`MELD.Raw.tar.gz`)은 내려받아 두었지만 변환에는 쓰지 않습니다.

### AI Hub 방송 콘텐츠 대본 요약 (`adapters/aihub_script_summary.py`)

원본은 라벨 zip(`TL1.zip`, `VL1.zip`)이며 한 파일이 지문 하나입니다. zip을 풀지 않고 읽습니다.

| 원본 | 공통 레코드 |
|---|---|
| zip 이름 `VL1`, `TL1` | `split` = `validation`, `train` |
| `Meta.passage_id` | `content_id` = `aihub_script_summary:SCRIPT-c_event-00002-00003` |
| `Meta.passage`의 줄 `화자]대사` | `segments[]` `type` = `dialogue`, `speaker`, `text` |
| `Meta.passage`의 그 밖의 줄 | `type` = `description` (지문·해설) |
| `Meta.doc_origin` (`걸어서세계속으로114`) | `program.title` = `걸어서세계속으로`, `program.episode` = 114 |
| `Meta.doc_name`이 `.txt` 이름이고 여덟 자리 날짜가 있음 (`…_20040630.txt`) | `program.air_date` = `2004-06-30` (연도가 `published_year`와 같을 때만) |
| `Meta.doc_name`이 파일 이름이 아님 | `title` = `doc_name` (방송분의 제목) |
| `Meta.published_year`, `publisher`, `doc_type` | `program.year`, `broadcaster`, `genre` |
| `Annotation.Summary1` | `annotations` = `{task: summary, kind: one_sentence}` |
| `Annotation.Summary2` | `kind` = `three_sentences` |
| `Annotation.Summary3` | `kind` = `twenty_percent` |

- 회차는 지문의 36%(33,968건), 방송일은 11%(10,458건)에서만 뽑힙니다. 회차와 방송일은 파일 이름의 규칙에서 추정한 값입니다.
- 시사·예능 지문은 `doc_origin`이 방송분의 제목이어서 `program.title`이 프로그램 이름이 아닌 경우가 있습니다.
- 같은 `passage_id`가 두 번 나오는 8건은 뒤의 것을 제외합니다. 검증 분할과 지문이 같은 학습 레코드 127건, 같은 대본에서 나온 학습 레코드 52,677건은 지우지 않고 `report.json`에 기록합니다.

### AI Hub 방송 콘텐츠 대화체 음성인식 (`adapters/aihub_asr.py`)

2021년 데이터(463, `aihub_broadcast_asr_2021`)와 2022년 데이터(71314, `aihub_broadcast_asr_2022`)를 한 어댑터가 읽습니다. 원본은 전사 zip이며 한 파일이 음성 파일 하나입니다.

| 원본 | 공통 레코드 |
|---|---|
| zip 이름 `VL…`, `TL…` | `split` = `validation`, `train` |
| `metadata.title` (`AHAAM21000001`) | `content_id`, `content_type` = `recording` |
| `metadata.program_title`(2021) 또는 `program`(2022) | `title`, `program.title`, `program.key` |
| `metadata.date` (`20210131`) | `program.air_date` = `2021-01-31`, `program.year` |
| `metadata.publisher`, `domain`(2021) 또는 `category`(2022) | `program.broadcaster`, `genre` |
| `utterance[].original_form` | `segments[].text` (`type` = `dialogue`) |
| `utterance[].speaker_id` | `speaker`. 화자 목록에 없는 `?`는 `null` |
| `utterance[].start`, `end` | `start_sec`, `end_sec` (`time_base` = `recording`) |
| `utterance[].intent` (2022) | `annotations` = `{task: intent, segment_index, label}` |
| `utterance[].summary` (2022) | `annotations` = `{task: summary, kind: topic, segment_index, text}` |

- 본문은 발음대로 적은 `original_form`입니다. 가려진 이름은 `&name1&`, 알아듣지 못한 구간은 `(())`로 남아 있습니다.
- 옮기지 않은 것: 숫자·영문을 함께 적은 `form`(`(십 년)/(10년)`), 화자의 나이·성별·역할, 잡음·배경음 표시, 용어(`term`), 주제 끝점(`endpoint`). `source.file`(`TL1.zip:공중파방송/강의_강연/AHAAM21000001.json`)로 원본을 찾을 수 있습니다.
- 달력에 없거나 2100년대로 적힌 방송일 7건은 `null`로 두고 `report.json`에 기록합니다.
- 2021년 데이터에서 전사가 완전히 같은 파일 3쌍은 한쪽을 제외합니다.
- 음성인식 과제의 정답은 본문 자체이므로 `annotations`에 따로 넣지 않습니다. 음성 원본은 받지 않았습니다.

### 공통 스키마로 옮기지 않은 데이터셋

AI Hub 영상이해(맥락)기술을 위한 방송 영상 콘텐츠(71)는 별도 형식(`native`)으로 둡니다. 구조와 이유는 [`native_aihub_video_context.md`](native_aihub_video_context.md)에 있습니다.

## 데이터셋 간 연계

`program.key`, `season`, `episode`가 같으면 같은 회차입니다. 실제로 MELD의 Friends 190개 회차는 모두 TVQA에도 있습니다(TVQA의 Friends는 236개 회차). 다만 두 데이터셋의 시각 기준이 달라(`episode`, `clip`) 시각을 바로 맞출 수는 없습니다.

한국어 데이터는 회차 번호가 없는 경우가 많아 `program.key`와 `air_date`로 같은 방송분을 찾습니다. 2021년과 2022년 음성인식 데이터에는 제목이 같은 프로그램이 14개 있습니다.

웹 비정형 데이터셋과도 같은 키로 연결할 계획이며, 한국어 프로그램은 제목 표기가 여러 가지일 수 있어 ETRI 콘텐츠 ID가 정해지면 `external_ids.etri_content_id`로 연결하는 쪽이 정확합니다.

## ETRI와 정할 것

- 콘텐츠 ID 체계와 `etri_content_id`를 채우는 방법
- 본문 종류(`type`)와 과제 종류(`task`)의 이름을 ETRI 스키마 용어에 맞출지
- 영상·음성 원본을 레코드에서 어떻게 가리킬지(지금은 필드를 두지 않음)
- 원본에 평가 분할이 없는 데이터셋(AI Hub)의 분할 비율과 기준. 지금은 원본의 학습·검증 분할을 그대로 둠
- 음성 전사의 본문을 발음 표기(`original_form`)와 숫자·영문 표기 중 무엇으로 할지
- 화자의 나이·성별·역할처럼 지금 옮기지 않는 정보가 필요한지
