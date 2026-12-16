"""Which matches go into training, validation and the two test sets.

The split is by match and by season, never by row: a shot from a match that is in
training must never be scored in testing, or the accuracy would be measuring
memorisation instead of generalisation.  Training is four full 2015/16 club
seasons; the temporal test is 2018-2023 football from the same leagues; the
out-of-distribution test is four international tournaments (different teams, a
different competition, a later era, and both men's and women's football).

StatsBomb's open data ships La Liga as 33-36 match samples per season rather than
full seasons, which is why the La Liga rows here are small and the 2015/16
seasons are complete.
"""
from __future__ import annotations

TRAIN = [
    (2, 27),      # Premier League 2015/2016   (380 matches)
    (12, 27),     # Serie A 2015/2016          (380)
    (11, 27),     # La Liga 2015/2016          (380)
    (7, 27),      # Ligue 1 2015/2016          (377)
]

VALID = [
    (11, 2),      # La Liga 2016/2017          (34)
    (11, 1),      # La Liga 2017/2018          (36)
]

TEST_TEMPORAL = [
    (11, 4),      # La Liga 2018/2019          (34)
    (11, 42),     # La Liga 2019/2020          (33)
    (11, 90),     # La Liga 2020/2021          (35)
    (7, 108),     # Ligue 1 2021/2022          (26)
    (7, 235),     # Ligue 1 2022/2023          (32)
]

TEST_OOD = [
    (43, 106),    # FIFA World Cup 2022        (64)
    (55, 282),    # UEFA Euro 2024             (51)
    (1267, 107),  # African Cup of Nations 2023 (52)
    (72, 107),    # Women's World Cup 2023     (64)
]

SPLITS = {"train": TRAIN, "valid": VALID, "test_temporal": TEST_TEMPORAL, "test_ood": TEST_OOD}
