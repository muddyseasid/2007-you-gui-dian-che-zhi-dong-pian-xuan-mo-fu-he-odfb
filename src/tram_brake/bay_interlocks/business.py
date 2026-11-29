from math import ceil, floor
from ..settings import SPEC


def evaluate(row, signals, y, limit, slack):
    a, b, c, d = signals
    room = min(y, row.readings[0])
    return limit - room, 1, '对称换装', None
