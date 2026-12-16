import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/data.py')
s = p.read_text(encoding='utf-8')
if 'def three_sixty' not in s:
    s = s.replace('''def prefetch(match_ids, workers: int = 4) -> None:''',
'''def three_sixty(match_id: int):
    """فريمات 360 (مكان كل اللاعبين في لحظة الحدث). مش موجودة لكل البطولات: بترجع None لو مش متاحة."""
    rel = f"three-sixty/{match_id}.json"
    try:
        return _get(rel)
    except Exception:  # noqa: BLE001
        return None


def prefetch(match_ids, workers: int = 4) -> None:''')
    p.write_text(s, encoding='utf-8')
    print('three_sixty added')
else:
    print('already there')
