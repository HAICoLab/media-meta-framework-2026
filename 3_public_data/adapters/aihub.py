"""AI Hub 원본 zip을 풀지 않고 읽기 위한 공통 도구.

AI Hub에서 받은 폴더는 "023.방송_콘텐츠_대본_요약_데이터/01.데이터/1.Training/라벨링데이터/TL1.zip"처럼
깊고 한글 이름이어서, 어댑터는 zip의 파일 이름만 적고 여기서 위치를 찾는다.
zip 안의 파일 이름은 데이터셋에 따라 UTF-8 또는 CP949다.
"""
import json
from pathlib import Path
import unicodedata
import zipfile


def locate(raw_dir, name):
    """raw_dir 아래에서 이름이 name인 zip을 찾는다. 없거나 여럿이면 FileNotFoundError."""
    wanted = unicodedata.normalize('NFC', name)
    found = [path for path in Path(raw_dir).rglob('*.zip') if unicodedata.normalize('NFC', path.name) == wanted]
    if len(found) != 1:
        raise FileNotFoundError(f'{raw_dir} 아래에 {name}이 {len(found)}개 있음(1개여야 함)')
    return found[0]


def json_members(zip_path):
    """zip 안의 JSON 파일을 (zip 안 경로, 내용) 쌍으로 차례로 내놓는다. 경로는 NFC이며 이름순이다."""
    for encoding in ('utf-8', 'cp949'):
        try:
            archive = zipfile.ZipFile(zip_path, metadata_encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise OSError(f'{zip_path}: 파일 이름의 인코딩을 알 수 없음')
    with archive:
        for info in sorted(archive.infolist(), key=lambda item: item.filename):
            if info.is_dir() or not info.filename.lower().endswith('.json'):
                continue
            path = unicodedata.normalize('NFC', info.filename).lstrip('/')
            yield path, json.loads(archive.read(info).decode('utf-8-sig'))


def read_member(zip_path, member):
    """json_members가 내놓은 경로(member)의 파일 하나를 다시 읽는다. 변환 결과를 원본과 대조할 때 쓴다."""
    for encoding in ('utf-8', 'cp949'):
        try:
            archive = zipfile.ZipFile(zip_path, metadata_encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise OSError(f'{zip_path}: 파일 이름의 인코딩을 알 수 없음')
    with archive:
        for info in archive.infolist():
            if unicodedata.normalize('NFC', info.filename).lstrip('/') == member:
                return json.loads(archive.read(info).decode('utf-8-sig'))
    raise KeyError(f'{zip_path}에 {member}가 없음')
