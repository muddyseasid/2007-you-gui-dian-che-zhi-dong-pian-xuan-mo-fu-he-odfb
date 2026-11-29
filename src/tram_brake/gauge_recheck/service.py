from dataclasses import replace

from ..settings import SPEC
from ..bay_interlocks.service import assemble
from ..wheelbook.service import finite, instant, required_text
from .contracts import GaugeBatch, Recheck

THICKNESS = SPEC['ranges'][0]


def decode_gauges(items):
    """Gauge calibration is shift-level config: invalid config fails the replay."""
    if not isinstance(items, list):
        raise ValueError('量具登记必须是列表')
    batches = {}
    for item in items:
        try:
            batch = required_text(item, 'batch')
            deviation = finite(item['deviation'])
        except (KeyError, TypeError) as exc:
            raise ValueError(f'量具登记无效: {exc}') from exc
        if deviation < 0:
            raise ValueError('量具偏差范围须为非负数')
        if batch in batches:
            raise ValueError(f'量具批次 {batch} 重复登记')
        batches[batch] = deviation
    return tuple(GaugeBatch(batch, deviation) for batch, deviation in batches.items())


def decode_rechecks(items):
    """Re-measurement records are a separate evidence stream and are not cut off at the shift boundary."""
    if not isinstance(items, list):
        raise ValueError('复测记录必须是列表')
    rechecks, diagnostics = [], []
    for line, item in enumerate(items, start=1):
        try:
            if not isinstance(item, dict):
                raise ValueError('记录必须是对象')
            ticket = required_text(item, 'ticket')
            thickness = finite(item['thickness'])
            low, high = THICKNESS
            if not low <= thickness <= high:
                raise ValueError('复测厚度超出设备量程')
            instrument = item.get('instrument')
            if instrument is not None:
                instrument = required_text(item, 'instrument')
            rechecks.append(Recheck(ticket, thickness, instrument or '校验合格量具',
                                    instant(item['received'])))
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            diagnostics.append({'line': line, 'reason': '无效复测记录', 'detail': str(exc)})
    return tuple(rechecks), diagnostics


def corrections(records, rechecks):
    """A qualified re-measurement corrects only the original gauge batch."""
    by_ticket = {record.ticket: record for record in records}
    chosen = {}
    diagnostics = []
    for recheck in rechecks:
        record = by_ticket.get(recheck.ticket)
        if record is None:
            diagnostics.append({'ticket': recheck.ticket, 'reason': '复测对象不在有效证据内'})
            continue
        if record.gauge is None:
            diagnostics.append({'ticket': recheck.ticket, 'reason': '复测对象缺少原量具批次'})
            continue
        delta = round(recheck.thickness - record.readings[0], 6)
        marker = (recheck.received, recheck.ticket)
        if record.gauge not in chosen or marker > chosen[record.gauge][0]:
            chosen[record.gauge] = (marker, recheck, delta)
    deltas = {}
    applied = []
    for batch, (_, recheck, delta) in sorted(chosen.items()):
        deltas[batch] = delta
        applied.append({'batch': batch, 'ticket': recheck.ticket, 'delta': delta,
                        'received': recheck.received.isoformat()})
    return deltas, applied, diagnostics


def shifted(records, batch, delta):
    """Same-batch thickness readings drift with the same deviation."""
    low, high = THICKNESS
    moved = []
    for record in records:
        if record.gauge == batch:
            thickness = min(high, max(low, record.readings[0] + delta))
            moved.append(replace(record, readings=(thickness, *record.readings[1:])))
        else:
            moved.append(record)
    return moved


def apply_corrections(records, deltas):
    for batch, delta in sorted(deltas.items()):
        records = shifted(records, batch, delta)
    return tuple(records)


def seating(rows):
    plan = {}
    for row in rows:
        plan[row['group']] = plan.get(row['group'], False) or row['units'] > 0
    return plan


def review(pending, model, capacity, limit, slack, gauges, settled, quota, baseline):
    """Cars whose seating conclusion flips within the gauge deviation wait for re-measurement."""
    known = {gauge.batch for gauge in gauges} | set(settled)
    active = [gauge for gauge in gauges if gauge.batch not in settled]
    base = seating(baseline)
    flips = {}
    for gauge in active:
        if gauge.deviation <= 0:
            continue
        if not any(record.gauge == gauge.batch for record in pending):
            continue
        for direction in (gauge.deviation, -gauge.deviation):
            scenario = assemble(shifted(pending, gauge.batch, direction), model, capacity, limit, slack)
            moved = seating(scenario)
            for group in set(base) | set(moved):
                if moved.get(group, False) != base.get(group, False):
                    flips.setdefault(group, set()).add(gauge.batch)
    held = {}
    for record in pending:
        if record.group in flips:
            held[record.ticket] = '量具批次 ' + '、'.join(sorted(flips[record.group])) + ' 偏差内入位结论不稳，待复测'
        elif record.gauge and record.gauge not in known:
            held[record.ticket] = '量具批次未登记校验偏差范围'
    if not held:
        return baseline, {'quota': quota, 'held': [], 'orders': [], 'backlog': []}
    rows = assemble(pending, model, capacity, limit, slack, hold=held)
    for row in rows:
        if row['ticket'] in held and row['reason'] == held[row['ticket']] and '待复测' in row['reason']:
            row['status'] = '候核'
    if not flips:
        return rows, {'quota': quota, 'held': sorted(held), 'orders': [], 'backlog': []}
    reference = {row['ticket']: row for row in baseline}
    deviations = {gauge.batch: gauge.deviation for gauge in active}
    orders = []
    for batch in sorted({batch for batches in flips.values() for batch in batches}):
        members = [record for record in pending
                   if record.gauge == batch and record.group in flips]
        if not members:
            members = [record for record in pending if record.gauge == batch]
        representative = min(members, key=lambda record: (reference[record.ticket]['prediction'], record.ticket))
        orders.append({'ticket': representative.ticket, 'group': representative.group, 'batch': batch,
                       'margin': reference[representative.ticket]['prediction'],
                       'deviation': deviations[batch],
                       'settles': sum(1 for batches in flips.values() if batches == {batch})})
    orders.sort(key=lambda order: (order['margin'], order['ticket']))
    return rows, {'quota': quota, 'held': sorted(held), 'orders': orders[:quota], 'backlog': orders[quota:]}
