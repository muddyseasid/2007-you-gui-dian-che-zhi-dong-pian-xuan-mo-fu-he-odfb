from copy import deepcopy
from dataclasses import replace
import json
import pytest
from tram_brake.workbench import Workbench
from tram_brake.fitment_register.service import Register
from tram_brake.gauge_recheck.service import shifted
from tram_brake.wheelbook.service import signature

ASSIGN = {'组合-16': '量具-甲', '组合-5': '量具-乙'}
GAUGES = [{'batch': '量具-甲', 'deviation': 2.0}, {'batch': '量具-乙', 'deviation': 2.5}]
LATE = '2026-11-29T10:10:00+08:00'


def payload_with_gauges(bench, rechecks=None, quota=1):
    payload = deepcopy(bench.payload)
    for ticket in payload['tickets']:
        if ticket['group'] in ASSIGN and ticket['actual'] is None:
            ticket['gauge'] = ASSIGN[ticket['group']]
    payload['gauges'] = deepcopy(GAUGES)
    payload['recheck_quota'] = quota
    if rechecks is not None:
        payload['rechecks'] = rechecks
    return payload


@pytest.fixture
def gauged(bench):
    return Workbench(payload_with_gauges(bench))


def test_same_batch_drifts_together(bench):
    records = [replace(row, gauge='量具-甲') for row in bench.rows if row.group == '组合-16']
    assert len(records) == 2
    moved = shifted(records, '量具-甲', 1.5)
    assert all(row.readings[0] - base.readings[0] == pytest.approx(1.5) for row, base in zip(moved, records))
    assert all(row.readings[1:] == base.readings[1:] for row, base in zip(moved, records))


def test_qualified_recheck_corrects_only_original_batch(bench):
    payload = payload_with_gauges(bench)
    payload['rechecks'] = [{'ticket': '2007-238', 'thickness': 15.1978, 'received': LATE}]
    corrected = Workbench(payload)
    before = {row.ticket: row for row in bench.rows}
    after = {row.ticket: row for row in corrected.rows}
    assert after['2007-238'].readings[0] == pytest.approx(before['2007-238'].readings[0] + 1.2)
    assert after['2007-237'].readings[0] == pytest.approx(before['2007-237'].readings[0] + 1.2)
    untouched = [ticket for ticket, row in after.items()
                 if row.gauge != '量具-甲' and row.readings != before[ticket].readings]
    assert untouched == []


def test_unstable_cars_wait_for_recheck(gauged):
    plan, _ = gauged.preview()
    held = {row['group'] for row in plan['rows'] if row['status'] == '候核'}
    assert held == {'组合-16', '组合-17', '组合-5'}
    for row in plan['rows']:
        if row['status'] == '候核':
            assert row['units'] == 0 and '待复测' in row['reason']
    assert set(plan['recheck']['held']) == {row['ticket'] for row in plan['rows'] if row['status'] == '候核'}
    assert plan['allocated'] <= plan['capacity']


def test_stable_cars_keep_conclusion_outside_deviation(gauged):
    plan, _ = gauged.preview()
    settled = [row for row in plan['rows'] if row['group'] == '组合-13']
    assert all(row['status'] == '已安排' for row in settled)


def test_recheck_order_is_quota_limited_lowest_margin_first(gauged):
    plan, _ = gauged.preview()
    recheck = plan['recheck']
    assert recheck['quota'] == 1
    assert len(recheck['orders']) == 1
    order = recheck['orders'][0]
    backlog = recheck['backlog']
    assert order['margin'] <= min(item['margin'] for item in backlog)
    assert order['batch'] == '量具-甲' and order['ticket'] == '2007-238'
    assert backlog[0]['batch'] == '量具-乙'


def test_order_annotation_counts_settled_cars(bench):
    payload = payload_with_gauges(bench, rechecks=[{'ticket': '2007-238', 'thickness': 15.1978,
                                                    'received': LATE}])
    plan, _ = Workbench(payload).preview()
    order = plan['recheck']['orders'][0]
    assert order['batch'] == '量具-乙' and order['settles'] == 2


def test_late_recheck_updates_pending_plan(bench, gauged):
    before, _ = gauged.preview()
    payload = payload_with_gauges(bench, rechecks=[{'ticket': '2007-238', 'thickness': 15.1978,
                                                    'instrument': '校验-7', 'received': LATE}])
    after, _ = Workbench(payload).preview()
    assert after['recheck']['applied'][0]['batch'] == '量具-甲'
    assert after['recheck']['applied'][0]['delta'] == pytest.approx(1.2)
    assert {row['group'] for row in after['rows'] if row['status'] == '候核'} == {'组合-16', '组合-5'}
    assert signature(after) != signature(before)
    assert after['rows'] != before['rows']


def test_correction_recomputes_wear_margin(bench):
    payload = payload_with_gauges(bench, rechecks=[{'ticket': '2007-238', 'thickness': 15.1978,
                                                    'received': LATE}])
    plan, _ = Workbench(payload).preview()
    row = next(row for row in plan['rows'] if row['ticket'] == '2007-238')
    assert row['prediction'] != pytest.approx(14.632813)
    assert row['readings'][0] == pytest.approx(15.1978)


def test_issued_receipt_keeps_original_judgment(gauged, bench, tmp_path):
    archive = Register(tmp_path / 'receipts.sqlite3')
    plan, fingerprint = gauged.preview()
    receipt, created = archive.commit(plan, fingerprint, None, '交班甲')
    assert created
    payload = payload_with_gauges(bench, rechecks=[{'ticket': '2007-238', 'thickness': 15.1978,
                                                    'received': LATE}])
    updated, _ = Workbench(payload).preview()
    assert signature(updated) != fingerprint
    kept = archive.lookup(fingerprint)
    assert kept.plan == plan
    assert kept.plan['rows'] != updated['rows']


def test_recheck_diagnostics_are_quarantined(bench):
    payload = payload_with_gauges(bench, rechecks=[
        {'ticket': '2007-404', 'thickness': 12.0, 'received': LATE},
        {'ticket': '2007-209', 'thickness': 12.0, 'received': LATE},
        {'ticket': '2007-238', 'thickness': 99.0, 'received': LATE},
        {'ticket': '2007-238', 'thickness': 12.0, 'received': 'not-a-time'},
    ])
    work = Workbench(payload)
    reasons = [item['reason'] for item in work.data_profile()['excluded']]
    assert reasons.count('复测对象不在有效证据内') == 1
    assert reasons.count('复测对象缺少原量具批次') == 1
    assert reasons.count('无效复测记录') == 2
    assert work.preview()[0]['allocated'] > 0


def test_latest_recheck_wins_per_batch(bench):
    payload = payload_with_gauges(bench, rechecks=[
        {'ticket': '2007-238', 'thickness': 15.1978, 'received': LATE},
        {'ticket': '2007-237', 'thickness': 20.0, 'received': '2026-11-29T11:10:00+08:00'},
    ])
    plan, _ = Workbench(payload).preview()
    assert plan['recheck']['applied'] == [
        {'batch': '量具-甲', 'ticket': '2007-237', 'delta': round(20.0 - 22.1396, 6),
         'received': '2026-11-29T03:10:00+00:00'}]


def test_zero_deviation_batch_never_holds(bench):
    payload = payload_with_gauges(bench)
    payload['gauges'] = [{'batch': '量具-甲', 'deviation': 0}, {'batch': '量具-乙', 'deviation': 0}]
    plan, _ = Workbench(payload).preview()
    assert plan['recheck']['held'] == [] and plan['recheck']['orders'] == []


def test_unregistered_gauge_batch_is_held(bench):
    payload = payload_with_gauges(bench)
    del payload['gauges'][1]
    plan, _ = Workbench(payload).preview()
    orphan = [row for row in plan['rows'] if row['group'] == '组合-5']
    assert all(row['status'] == '复核' and '未登记' in row['reason'] for row in orphan)
    assert all(row['units'] == 0 for row in orphan)


def test_replay_is_order_independent(bench):
    first, _ = Workbench(payload_with_gauges(bench)).preview()
    flipped = payload_with_gauges(bench)
    flipped['tickets'] = list(reversed(flipped['tickets']))
    second, _ = Workbench(flipped).preview()
    assert first['rows'] == second['rows'] and first['recheck'] == second['recheck']


def test_invalid_gauge_config_fails(bench):
    payload = payload_with_gauges(bench)
    payload['gauges'] = [{'batch': '量具-甲', 'deviation': 2.0}, {'batch': '量具-甲', 'deviation': 1.0}]
    with pytest.raises(ValueError, match='重复登记'):
        Workbench(payload)
    payload['gauges'] = [{'batch': '量具-甲', 'deviation': -0.5}]
    with pytest.raises(ValueError, match='非负'):
        Workbench(payload)


def test_invalid_quota_fails(bench):
    payload = payload_with_gauges(bench, quota=-1)
    with pytest.raises(ValueError, match='复测名额'):
        Workbench(payload)


def test_sample_recheck_file():
    import pathlib
    sample = json.loads(pathlib.Path('sample_data/recheck.json').read_text(encoding='utf-8'))
    work = Workbench(sample)
    plan, fingerprint = work.preview()
    assert plan['recheck']['applied'][0]['batch'] == '量具-甲'
    assert {row['group'] for row in plan['rows'] if row['status'] == '候核'} == {'组合-16', '组合-5'}
    assert len(plan['recheck']['orders']) <= plan['recheck']['quota']
    assert plan['allocated'] + plan['overhead'] <= plan['capacity']
    assert len(fingerprint) == 64
