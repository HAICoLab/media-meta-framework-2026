# 형식의 계층

변환 결과가 어떤 층으로 이루어져 있는지 위에서부터 설명합니다. 각 층에는 예시 하나만 두었고, 필드 전체는 층마다 적어 둔 상세 문서에 있습니다.

```text
1. 전체 목록        catalog.json                       데이터셋 7종이 어디에 어떤 형식으로 있는가
   │
2. 데이터셋 카드    <언어>/<형식>/<dataset_id>/dataset.json    출처, 라이선스, 과제, 건수
   │                + report.json                              정제에서 발견하고 처리한 것
   │
3. 데이터 파일      형식에 따라 둘로 갈림
   ├─ 공통 형식 (common)   <분할>.jsonl             한 줄 = 콘텐츠 하나(레코드)
   │   │
   │   4. 레코드 내부
   │      ├─ 식별·분류     content_id, dataset_id, split, content_type, language
   │      ├─ 프로그램      program { key, title, season, episode, air_date, broadcaster, genre }
   │      ├─ 본문          segments[] { type, speaker, text, start_sec, end_sec }
   │      └─ 정답          annotations[] { task, … }
   │           │
   │           5. 과제별 정답   summary / qa / emotion / sentiment / intent
   │
   └─ 별도 형식 (native)   데이터셋마다 다름. 원본 필드를 유지
       └─ aihub_video_context: <분할>.objects.jsonl, <분할>.clips.jsonl, categories.json
```

1·2층은 일곱 데이터셋이 모두 같습니다. 3층부터 형식에 따라 갈립니다.

## 1층. 전체 목록 (`catalog.json`)

출력 폴더 맨 위에 하나 있습니다. 어떤 데이터셋이 있고 어디에 있는지를 여기서 찾습니다.

```json
{"dataset_id": "aihub_script_summary", "name": "AI Hub 방송 콘텐츠 대본 요약 데이터",
 "language": "ko", "format": "common", "path": "ko/common/aihub_script_summary", "status": "passed",
 "tasks": ["summary"], "license": "AI Hub 이용정책", "has_time_info": false,
 "splits": {"train": 84357, "validation": 9999, "test": 0}}
```

분류 기준은 두 가지입니다.

| 기준 | 값 | 뜻 |
|---|---|---|
| `language` | `ko`, `en` | 본문의 언어. 폴더의 첫 단계 |
| `format` | `common` | 공통 레코드로 변환함 |
| | `native` | 공통 레코드에 맞지 않아 원본 필드를 유지함 |

## 2층. 데이터셋 카드 (`dataset.json`, `report.json`)

데이터셋 폴더마다 있습니다. 형식과 상관없이 같은 항목을 갖습니다.

- `dataset.json`: 이름, 출처 주소, 라이선스, 상업적 이용 조건, 언어, 콘텐츠 종류, 과제, 시간 정보 유무, 분할별 건수, 원본 파일의 크기와 해시
- `report.json`: 변환 결과(`passed`/`failed`), 분할별 건수, 정제에서 발견한 문제의 종류별 건수와 예시

## 3층. 데이터 파일

### 공통 형식

분할마다 JSONL 파일이 하나이고, 한 줄이 콘텐츠 하나입니다. 무엇이 "하나"인지는 데이터셋마다 다르지만 줄의 구조는 같습니다.

| 데이터셋 | 한 줄(레코드) | 본문 | 정답 |
|---|---|---|---|
| aihub_script_summary | 대본 지문 | 대사, 지문 | 요약(한 문장, 세 문장, 20%) |
| aihub_broadcast_asr_2021 | 음성 파일 | 발화(시각 있음) | 없음(본문이 곧 전사) |
| aihub_broadcast_asr_2022 | 음성 파일 | 발화(시각 있음) | 의도, 주제 구간 요약 |
| moviesum | 영화 | 장면 머리말, 지문, 대사 | 줄거리 요약 |
| tvqa | 클립 | 자막(시각 있음) | 선다형 문항 |
| meld | 대화 | 발화(시각 있음) | 감정, 감성 |

### 별도 형식

공통 레코드는 글을 중심으로 하므로, 글이 없는 데이터는 담을 수 없습니다. 지금은 영상 라벨인 `aihub_video_context` 하나가 여기에 속합니다. 한 줄이 프레임 하나(객체 위치) 또는 클립 하나(맥락 분류)이며 필드 이름은 원본과 같습니다. 상세는 [`native_aihub_video_context.md`](native_aihub_video_context.md)에 있습니다.

## 4층. 공통 레코드의 내부

레코드는 네 묶음으로 되어 있습니다.

```json
{
  "schema_version": "0.2",
  "content_id": "aihub_broadcast_asr_2022:A221611",
  "dataset_id": "aihub_broadcast_asr_2022", "split": "validation",
  "content_type": "recording", "language": "ko",
  "title": "최형만 김성경의 속 시원한 라디오",

  "program": {"key": "최형만_김성경의_속_시원한_라디오", "title": "최형만 김성경의 속 시원한 라디오",
              "season": null, "episode": null, "episode_end": null, "year": 2007,
              "air_date": "2007-02-24", "broadcaster": "EBS", "genre": ["교양"]},
  "external_ids": {"etri_content_id": null},

  "time_base": "recording",
  "segments": [
    {"index": 0, "type": "dialogue", "speaker": "0001", "text": "네 &name1&",
     "start_sec": 0.0, "end_sec": 1.916, "scene_index": null}
  ],

  "annotations": [
    {"task": "intent", "segment_index": 0, "label": "단순 진술"}
  ],

  "source": {"file": "VL_교양.zip:A221611.json", "key": "A221611"}
}
```

| 묶음 | 필드 | 역할 |
|---|---|---|
| 식별·분류 | `content_id`, `dataset_id`, `split`, `content_type`, `language`, `title`, `source` | 이 레코드가 무엇이고 원본의 어디에서 왔는가 |
| 프로그램 | `program`, `external_ids` | 다른 데이터와 같은 프로그램·방송분을 잇는 키. ETRI 콘텐츠 ID 자리 포함 |
| 본문 | `time_base`, `segments[]` | 순서가 있는 글. 화자와 시각은 있으면 채우고 없으면 `null` |
| 정답 | `annotations[]` | 과제별 정답. 본문 하나 또는 레코드 전체를 가리킴 |

모든 데이터셋에서 통일되는 것은 앞의 세 묶음입니다. 정답은 과제마다 필드가 다릅니다.

## 5층. 과제별 정답

`task`가 종류를 정하고, 나머지 필드는 종류마다 정해져 있습니다.

| `task` | 가리키는 대상 | 필드 | 쓰는 데이터셋 |
|---|---|---|---|
| `summary` | 레코드 전체 또는 본문 구간 | `kind`, `segment_index`, `text` | moviesum, aihub_script_summary, aihub_broadcast_asr_2022 |
| `qa` | 레코드 전체(근거 구간의 시각) | `source_id`, `question`, `choices`, `answer_index`, `start_sec`, `end_sec` | tvqa |
| `emotion` | 본문 하나 | `segment_index`, `label` | meld |
| `sentiment` | 본문 하나 | `segment_index`, `label` | meld |
| `intent` | 본문 하나 | `segment_index`, `label` | aihub_broadcast_asr_2022 |

새 과제가 생기면 이 표에 한 줄이 늘어납니다. 위의 층은 바뀌지 않습니다.

## 어디까지가 공통인가

| 층 | 일곱 데이터셋이 같은가 |
|---|---|
| 1. 전체 목록 | 같음 |
| 2. 데이터셋 카드 | 같음 |
| 3. 데이터 파일 | 공통 형식 여섯 개는 같음. 별도 형식은 다름 |
| 4. 레코드의 식별·프로그램·본문 | 공통 형식 여섯 개는 같음 |
| 5. 과제별 정답 | 과제가 같은 것끼리만 같음 |

이 스키마는 ETRI 정규화 스키마를 받기 전의 제안안(v0.2)입니다. 규격이 정해지면 4·5층의 필드 이름과 어댑터의 대응표를 바꾸며, 1~3층의 구성은 그대로 씁니다.

## 더 자세히

- 공통 형식의 필드 전체, 정제 규칙, 데이터셋별 대응표: [`common_schema.md`](common_schema.md)
- 별도 형식의 필드와 옮기지 않는 이유: [`native_aihub_video_context.md`](native_aihub_video_context.md)
- 원본의 출처, 이용 조건, 실측 결과: [`dataset_survey.md`](dataset_survey.md)
