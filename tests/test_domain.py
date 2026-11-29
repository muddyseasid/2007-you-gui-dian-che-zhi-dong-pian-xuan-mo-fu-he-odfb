from dataclasses import replace
from tram_brake.settings import SPEC
from tram_brake.bay_interlocks.allocation import choose
from tram_brake.bay_interlocks.business import evaluate
from tram_brake.bay_interlocks.service import Candidate


def candidate(ticket, group, score, units=1, route='普通', held=None, raw=(0,0,0,0), zone=None):
    return Candidate(ticket, group, zone or SPEC['zones'][0], .5, raw, score, units, route, held, None)


def test_field_rule_with_known_readings(bench):
    record = bench.split.pending[0]
    assert evaluate(replace(record,readings=(24,1,20,.1)),(.8,.2,.2,.2),9,16,0)[0] == 7


def test_domain_allocation_with_exact_expected_tasks():
    rows = [candidate('a','g',4),candidate('b','g',-1),candidate('c','h',2)]
    assert choose(rows, 3) == {'a':1,'b':1}
    assert choose(list(reversed(rows)), 3) == {'a':1,'b':1}
