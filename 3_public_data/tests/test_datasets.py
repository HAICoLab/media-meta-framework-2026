"""어댑터별 변환, 정제, 중복 제거, 스키마 검증을 작은 가짜 원본으로 확인한다."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common_schema as cs
import datasets
import make_json_datasets as flow
import run_all
from adapters import aihub_asr, aihub_script_summary, meld, moviesum, tvqa
from native import aihub_video_context

SCRIPT = ('<script><scene><stage_direction>INT.  ROOM -- DAY</stage_direction>'
          '<scene_description>TOM -LRB- 40 -RRB- sits .</scene_description>'
          '<character>TOM</character><parenthetical>( quietly )</parenthetical>'
          '<dialogue>Hello.</dialogue><dialogue>   </dialogue>'
          '<scene_description>He leaves .</scene_description><dialogue>Bye.</dialogue></scene></script>')


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raw, self.out = Path(self.tmp.name) / 'raw', Path(self.tmp.name) / 'out'
        self.raw.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write_jsonl(self, name, rows):
        path = self.raw / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')

    def test_moviesum(self):
        movie = {'movie_name': 'A Film_1999', 'imdb_id': 'tt1', 'script': SCRIPT, 'summary': 'Tom  leaves.'}
        self.write_jsonl('test.jsonl', [movie])
        self.write_jsonl('val.jsonl', [])
        self.write_jsonl('train.jsonl', [dict(movie, movie_name='A Film (Draft)_1999'),
                                         dict(movie, movie_name='Other_2001', summary='Different.')])
        report = flow.convert(moviesum, self.raw, self.out)
        self.assertEqual(report['status'], 'passed')
        # 본문·정답이 같은 train 레코드는 빠지고 test 쪽이 남는다
        self.assertEqual([report['counts'][s]['contents'] for s in cs.SPLITS], [1, 0, 1])
        self.assertEqual(report['issues']['본문·정답이 같은 레코드(뒤 레코드 제외)']['count'], 1)
        self.assertEqual(report['same_external_id'], {
            'groups': 1, 'across_splits': 1,
            'items': {'imdb_id=tt1': [['moviesum:A Film_1999', 'test'], ['moviesum:Other_2001', 'train']]}})
        rec = read_jsonl(self.out / 'test.jsonl')[0]
        self.assertEqual((rec['title'], rec['program']['key'], rec['program']['year']), ('A Film', 'a_film_1999', 1999))
        self.assertEqual([(s['type'], s['speaker'], s['text'], s['scene_index']) for s in rec['segments']], [
            ('scene_heading', None, 'INT. ROOM -- DAY', 0), ('description', None, 'TOM ( 40 ) sits .', 0),
            ('parenthetical', 'TOM', '( quietly )', 0), ('dialogue', 'TOM', 'Hello.', 0),
            ('description', None, 'He leaves .', 0), ('dialogue', None, 'Bye.', 0)])
        self.assertEqual(rec['annotations'], [{'task': 'summary', 'kind': 'full', 'segment_index': None, 'text': 'Tom leaves.'}])
        self.assertEqual(json.loads((self.out / 'dataset.json').read_text())['splits'],
                         {'train': 1, 'validation': 0, 'test': 1})

    def test_tvqa(self):
        qa = {'a0': 'A', 'a1': 'B', 'a2': 'C', 'a3': 'D', 'a4': 'E', 'q': 'Who?', 'show_name': 'Friends'}
        self.write_jsonl('tvqa_qa_release/tvqa_train.jsonl', [
            dict(qa, qid=1, answer_idx=2, ts='1.5-3', vid_name='friends_s06e24-25_seg02_clip_01'),
            dict(qa, qid=2, answer_idx=0, ts='NaN-NaN', vid_name='friends_s06e24-25_seg02_clip_01')])
        self.write_jsonl('tvqa_qa_release/tvqa_val.jsonl', [])
        self.write_jsonl('tvqa_qa_release/tvqa_test_public.jsonl', [dict(qa, qid=3, ts='0-1', vid_name='s01e02_seg01_clip_00')])
        subs = self.raw / 'tvqa_subtitles'
        subs.mkdir()
        (subs / 'friends_s06e24-25_seg02_clip_01.srt').write_text(
            '1\n00:00:01,500 --> 00:00:03,000\n(Ross:)Hi\nthere. (Rachel:)Hey.\n\n2\n00:00:04,000 --> 00:00:05,250\nOkay.\n')
        (subs / 's01e02_seg01_clip_00.srt').write_text('1\n00:00:00,000 --> 00:00:01,000\nBazinga.\n')
        (subs / 'house_s01e01_seg01_clip_00.srt').write_text('1\n00:00:00,000 --> 00:00:01,000\nUnused.\n')
        report = flow.convert(tvqa, self.raw, self.out)
        self.assertEqual(report['status'], 'passed')
        self.assertEqual({k: v['count'] for k, v in report['issues'].items()},
                         {'문항 근거 구간 없음(NaN)': 1, '문항 없는 자막(변환 제외)': 1})
        rec = read_jsonl(self.out / 'train.jsonl')[0]
        self.assertEqual((rec['program']['key'], rec['program']['season'], rec['program']['episode'],
                          rec['program']['episode_end'], rec['time_base']), ('friends', 6, 24, 25, 'clip'))
        self.assertEqual([(s['speaker'], s['text'], s['start_sec'], s['end_sec']) for s in rec['segments']], [
            ('Ross', 'Hi there.', 1.5, 3.0), ('Rachel', 'Hey.', 1.5, 3.0), (None, 'Okay.', 4.0, 5.25)])
        self.assertEqual([(a['source_id'], a['answer_index'], a['start_sec'], a['end_sec']) for a in rec['annotations']],
                         [('1', 2, 1.5, 3.0), ('2', 0, None, None)])
        test = read_jsonl(self.out / 'test.jsonl')[0]
        self.assertEqual((test['title'], test['annotations'][0]['answer_index']), ('The Big Bang Theory', None))

    def test_meld(self):
        header = ['Sr No.', 'Utterance', 'Speaker', 'Emotion', 'Sentiment', 'Dialogue_ID', 'Utterance_ID',
                  'Season', 'Episode', 'StartTime', 'EndTime']
        rows = {'train': [[1, 'Second.', 'Joey', 'joy', 'positive', 0, 1, 8, 21, '00:16:21,940', '00:16:23,442'],
                          [2, 'First, really.', 'Chandler', 'neutral', 'neutral', 0, 0, 8, 21, '00:16:16,059', '00:16:21,731']],
                'dev': [], 'test': [[1, 'Hi.', 'Ross', 'neutral', 'neutral', 0, 0, 1, 1, '00:00:01,000', '00:00:02,000']]}
        for split, body in rows.items():
            with open(self.raw / f'{split}_sent_emo.csv', 'w', encoding='utf-8', newline='') as handle:
                csv.writer(handle).writerows([header] + body)
        report = flow.convert(meld, self.raw, self.out)
        self.assertEqual(report['status'], 'passed')
        rec = read_jsonl(self.out / 'train.jsonl')[0]
        self.assertEqual((rec['content_id'], rec['program']['season'], rec['program']['episode'], rec['time_base']),
                         ('meld:train_dia0', 8, 21, 'episode'))
        self.assertEqual([(s['speaker'], s['start_sec']) for s in rec['segments']], [('Chandler', 976.059), ('Joey', 981.94)])
        self.assertEqual(rec['annotations'][2:], [{'task': 'emotion', 'segment_index': 1, 'label': 'joy'},
                                                  {'task': 'sentiment', 'segment_index': 1, 'label': 'positive'}])
        self.assertEqual(read_jsonl(self.out / 'test.jsonl')[0]['content_id'], 'meld:test_dia0')

    def write_zip(self, name, files, folder='데이터/라벨링데이터'):
        path = self.raw / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, 'w') as archive:
            for member, value in files.items():
                archive.writestr(member, json.dumps(value, ensure_ascii=False))

    def test_aihub_script_summary(self):
        def passage(number, doc_name, origin, text, **summaries):
            meta = {'doc_id': 'SCRIPT-x-1', 'doc_type': 'fm_drama', 'doc_name': doc_name, 'doc_origin': origin,
                    'publisher': 'KBS', 'published_year': '2004', 'passage_id': f'SCRIPT-x-1-{number}', 'passage': text}
            return {'Meta': meta, 'Annotation': {'Summary1': '', 'Summary2': '', 'Summary3': '', **summaries}}
        self.write_zip('VL1.zip', {'fm_drama/20per/a.json': passage(
            1, '80630_NC_금쪽같은내새끼012_20040630.txt', '금쪽같은내새끼012', '영희]안녕.\n문이 열린다.',
            Summary1='인사한다.', Summary3='영희가 인사한다.')})
        self.write_zip('TL1.zip', {
            'fm_drama/3sent/b.json': passage(2, '오늘의 이야기', '오늘의 이야기', '영희]안녕.\n문이 열린다.', Summary1='다른 요약.'),
            'fm_drama/3sent/c.json': passage(3, '(((', '(((', '해설만 있다.', Summary1='요약.'),
            'fm_drama/3sent/d.json': passage(4, '제목', '제목', '요약이 없다.')})
        report = flow.convert(aihub_script_summary, self.raw, self.out)
        self.assertEqual(report['status'], 'passed')
        self.assertEqual({k: v['count'] for k, v in report['issues'].items()}, {
            '검증 분할과 같은 대본에서 나온 학습 레코드(남김)': 3, '검증 분할과 지문이 같은 학습 레코드(남김)': 1,
            '요약 없는 지문(변환 제외)': 1})
        rec = read_jsonl(self.out / 'validation.jsonl')[0]
        program = rec['program']
        self.assertEqual((rec['title'], program['key'], program['episode'], program['air_date'], program['year'],
                          program['broadcaster'], program['genre']),
                         ('금쪽같은내새끼', '금쪽같은내새끼', 12, '2004-06-30', 2004, 'KBS', ['fm_drama']))
        self.assertEqual([(s['type'], s['speaker'], s['text']) for s in rec['segments']],
                         [('dialogue', '영희', '안녕.'), ('description', None, '문이 열린다.')])
        self.assertEqual([(a['kind'], a['segment_index'], a['text']) for a in rec['annotations']],
                         [('one_sentence', None, '인사한다.'), ('twenty_percent', None, '영희가 인사한다.')])
        train = read_jsonl(self.out / 'train.jsonl')
        self.assertEqual([(r['title'], r['program']['key'], r['program']['episode']) for r in train],
                         [('오늘의 이야기', '오늘의_이야기', None), ('SCRIPT-x-1', 'script_x_1', None)])
        self.assertEqual(json.loads((self.out / 'dataset.json').read_text())['raw_files'][0]['file'], 'VL1.zip')

    def test_aihub_asr(self):
        def recording(title, date, utterances, **names):
            return {'metadata': {'title': title, 'date': date, 'publisher': 'EBS', **names},
                    'speaker': [{'id': '0001', 'role': '진행자'}], 'utterance': utterances}
        talk = [{'id': 'B1.1', 'speaker_id': '0001', 'start': 0.0, 'end': 1.5, 'form': '(십 년)/(10년)',
                 'original_form': '십 년', 'intent': ['단순 진술', '주장'], 'summary': None},
                {'id': 'B1.2', 'speaker_id': '?', 'start': 1.5, 'end': 2.0, 'form': '네', 'original_form': '네',
                 'intent': None, 'summary': '십 년을 말했다.'}]
        for genre in aihub_asr._GENRES:
            self.write_zip(f'VL_{genre}.zip', {})
            self.write_zip(f'TL_{genre}.zip', {'/B1.json': recording('B1', '20210827', talk, program='경제 쇼', category='교양')}
                           if genre == '교양' else {})
        report = flow.convert(aihub_asr.V2022, self.raw, self.out)
        self.assertEqual(report['status'], 'passed')
        self.assertEqual(report['issues']['화자를 알 수 없는 발화']['count'], 1)
        rec = read_jsonl(self.out / 'train.jsonl')[0]
        self.assertEqual((rec['content_id'], rec['content_type'], rec['time_base'], rec['source']['file']),
                         ('aihub_broadcast_asr_2022:B1', 'recording', 'recording', 'TL_교양.zip:B1.json'))
        self.assertEqual((rec['program']['key'], rec['program']['air_date'], rec['program']['year'], rec['program']['genre']),
                         ('경제_쇼', '2021-08-27', 2021, ['교양']))
        self.assertEqual([(s['speaker'], s['text'], s['start_sec'], s['end_sec']) for s in rec['segments']],
                         [('0001', '십 년', 0.0, 1.5), (None, '네', 1.5, 2.0)])
        self.assertEqual(rec['annotations'], [
            {'task': 'intent', 'segment_index': 0, 'label': '단순 진술'}, {'task': 'intent', 'segment_index': 0, 'label': '주장'},
            {'task': 'summary', 'kind': 'topic', 'segment_index': 1, 'text': '십 년을 말했다.'}])

    def test_aihub_asr_2021_names_and_bad_date(self):
        self.write_zip('VL1.zip', {})
        for number in range(1, 11):
            files = {}
            if number == 1:      # 2021년 데이터는 시각이 문자열이고 프로그램·분야의 필드 이름이 다르다
                files = {'라디오/뉴스/A1.json': {
                    'metadata': {'title': 'A1', 'date': '21010601', 'publisher': 'TBS', 'program_title': '', 'domain': '뉴스'},
                    'speaker': [{'id': 'AH0001'}],
                    'utterance': [{'id': 'A1.1', 'speaker_id': 'AH0001', 'start': '0.000', 'end': '14.626',
                                   'form': '안녕 /(noise)', 'original_form': '안녕'}]}}
            self.write_zip(f'TL{number}.zip', files)
        report = flow.convert(aihub_asr.V2021, self.raw, self.out)
        self.assertEqual({k: v['count'] for k, v in report['issues'].items()},
                         {'읽을 수 없는 방송일': 1, '프로그램 제목 없음(파일 이름으로 대신함)': 1})
        rec = read_jsonl(self.out / 'train.jsonl')[0]
        self.assertEqual((rec['title'], rec['program']['air_date'], rec['program']['year'], rec['program']['genre']),
                         ('A1', None, None, ['뉴스']))
        self.assertEqual((rec['segments'][0]['end_sec'], rec['annotations']), (14.626, []))
        self.assertIsNone(aihub_asr.V2021.trace(self.raw, rec))
        rec['segments'][0]['text'] = '바뀜'
        self.assertEqual(aihub_asr.V2021.trace(self.raw, rec), '본문 또는 시각이 원본과 다름')

    def test_aihub_video_context_native(self):
        objects = [{'id': 0, 'name': '사람'}, {'id': 1, 'name': '자전거'}]
        contexts = [{'id': 0, 'L1': '기타', 'L2': '기타', 'L3': '기타'}, {'id': 5, 'L1': '상호 작용', 'L2': '인사', 'L3': '세배'}]
        frame = {'filepath': '/EBS/program-0000/video-0001/0000000010.png',
                 'objects': [{'category_id': 0, 'bbox': [1, 2, 3, 4]}, {'category_id': 1, 'bbox': [5, 6, 0, 8]}]}

        def clip(number, category, length, frames=()):
            return {'filepath': f'/EBS/program-0000/video-0001/clip-{number:04d}.mp4', 'category_id': category,
                    'length_sec': length, 'frames': list(frames)}

        def context_file(clips):
            return {'annotation': {'clips': clips}, 'context_categories': contexts, 'object_categories': objects}
        # 같은 프레임이 객체 종류별 파일마다 반복된다
        both = {'00. 사람/사람.json': {'annotation': {'frames': [frame]}, 'categories': objects},
                '01. 탈것/자전거.json': {'annotation': {'frames': [frame]}, 'categories': objects}, 'desktop.ini': {}}
        self.write_zip('01. 객체.zip', both, folder='01. Training/라벨')
        self.write_zip('01. 객체.zip', {}, folder='02. Validation/라벨')
        self.write_zip('02. 맥락.zip', {'기타/기타.json': context_file([clip(1, 0, 7)])}, folder='02. Validation/라벨')
        self.write_zip('02. 맥락.zip', {
            '기타/기타.json': context_file([clip(1, 0, 7), clip(2, 0, 0)]),
            '인사/세배.json': context_file([clip(3, 5, 3, [frame]), clip(3, 5, 3, [frame]), clip(2, 5, 9)])},
            folder='01. Training/라벨')
        report = aihub_video_context.convert(self.raw, self.out)
        self.assertEqual(report['status'], 'passed')
        self.assertEqual({k: v['count'] for k, v in report['issues'].items()}, {
            '같은 클립인데 분류가 다름(앞의 것을 남김)': 1, '검증 분할에도 있는 클립(학습에서 제외)': 1,
            '두 번 나온 클립(뒤의 것 제외)': 1, '의심스러운 객체 위치(남김)': 2, '잘못된 클립 길이(비움)': 1})
        self.assertEqual(report['counts']['train'], {'frames': 1, 'objects': 2, 'clips': 2, 'clip_seconds': 3, 'clip_frames': 1})
        self.assertEqual(read_jsonl(self.out / 'train.objects.jsonl'), [frame])
        self.assertEqual([(c['filepath'][-13:], c['category_id'], c['length_sec']) for c in read_jsonl(self.out / 'train.clips.jsonl')],
                         [('clip-0002.mp4', 0, None), ('clip-0003.mp4', 5, 3)])
        self.assertEqual(json.loads((self.out / 'categories.json').read_text())['context_categories'], contexts)
        self.assertEqual(aihub_video_context.verify(self.out), [])
        with open(self.out / 'train.clips.jsonl', 'a') as handle:      # 결과를 망가뜨리면 검증이 잡는다
            handle.write(json.dumps(clip(3, 99, 3)) + '\n')
        self.assertEqual(len(aihub_video_context.verify(self.out)), 3)

    def test_catalog_lists_every_dataset(self):
        header = ['Utterance', 'Speaker', 'Emotion', 'Sentiment', 'Dialogue_ID', 'Utterance_ID', 'Season', 'Episode', 'StartTime', 'EndTime']
        (self.raw / 'meld').mkdir()
        for split in ('train', 'dev', 'test'):
            with open(self.raw / 'meld' / f'{split}_sent_emo.csv', 'w', encoding='utf-8', newline='') as handle:
                csv.writer(handle).writerows([header, ['Hi.', 'Ross', 'joy', 'positive', 0, 0, 1, 1, '00:00:01,000', '00:00:02,000']])
        result = run_all.run_one('meld', str(self.raw), str(self.out))
        self.assertEqual((result['status'], (self.out / 'en/common/meld/train.jsonl').is_file()), ('passed', True))
        self.assertEqual(run_all.run_one('tvqa', str(self.raw), str(self.out))['status'], 'failed')      # 원본 없음
        catalog = run_all.build_catalog(self.out)
        self.assertEqual([item['dataset_id'] for item in catalog['datasets']], list(datasets.BY_ID))
        by_id = {item['dataset_id']: item for item in catalog['datasets']}
        self.assertEqual((by_id['meld']['status'], by_id['meld']['path'], by_id['meld']['splits']['test']), ('passed', 'en/common/meld', 1))
        self.assertEqual((by_id['aihub_video_context']['status'], by_id['aihub_video_context']['path']),
                         ('missing', 'ko/native/aihub_video_context'))


class Schema(unittest.TestCase):
    def record(self):
        segments = [cs.segment('dialogue', ' Hi​  there ', speaker=' A '), cs.segment('dialogue', ' '),
                    cs.segment('dialogue', 'Bye', start_sec=5, end_sec=2)]
        annotations = [{'task': 'emotion', 'segment_index': 1, 'label': 'joy'},
                       {'task': 'emotion', 'segment_index': 2, 'label': 'anger'}]
        return cs.record('x', 'k', 'train', 'dialogue', 'en', 'T', cs.program('T'), segments, annotations, 'f')

    def test_clean_reindexes_and_drops(self):
        rec = self.record()
        self.assertEqual(sorted(cs.clean_record(rec)), ['본문 없는 정답 제거', '빈 본문 제거', '잘못된 시간 구간'])
        self.assertEqual([(s['index'], s['speaker'], s['text'], s['start_sec']) for s in rec['segments']],
                         [(0, 'A', 'Hi there', None), (1, None, 'Bye', None)])
        self.assertEqual(rec['annotations'], [{'task': 'emotion', 'segment_index': 1, 'label': 'anger'}])
        self.assertEqual(cs.validate_record(rec), [])

    def test_validate_rejects(self):
        def broken(change):
            rec = self.record()
            cs.clean_record(rec)
            change(rec)
            return cs.validate_record(rec)
        self.assertTrue(broken(lambda r: r.update(split='dev')))
        self.assertTrue(broken(lambda r: r['segments'][0].update(type='subtitle')))
        self.assertTrue(broken(lambda r: r['segments'][0].update(start_sec=1.0, end_sec=2.0)))   # time_base 없음
        self.assertTrue(broken(lambda r: r['annotations'][0].update(segment_index=9)))
        self.assertTrue(broken(lambda r: r['annotations'].append({'task': 'caption', 'text': 'x'})))
        summary = {'task': 'summary', 'kind': 'full', 'segment_index': None, 'text': 'x'}
        self.assertFalse(broken(lambda r: r['annotations'].append(dict(summary))))
        self.assertTrue(broken(lambda r: r['annotations'].append(dict(summary, kind='short'))))
        self.assertTrue(broken(lambda r: r['annotations'].append(dict(summary, segment_index=9))))
        self.assertTrue(broken(lambda r: r['program'].update(air_date='20210131')))
        self.assertTrue(broken(lambda r: r.pop('source')))

    def test_slug(self):
        self.assertEqual(cs.slug("Grey's Anatomy"), 'greys_anatomy')
        self.assertEqual(cs.slug('무한도전  (2005)'), '무한도전_2005')


if __name__ == '__main__':
    unittest.main()
