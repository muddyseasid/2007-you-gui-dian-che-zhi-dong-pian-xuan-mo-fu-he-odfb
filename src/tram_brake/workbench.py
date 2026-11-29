from dataclasses import asdict
from math import isfinite

from .settings import SPEC
from .wheelbook.service import instant, read_fixture, signature, snapshot
from .wear_indicators.service import describe
from .lining_quantile.service import fit, predict
from .lining_quantile.explain import local_probe, training_identity
from .bay_interlocks.compare import compare
from .route_validation.service import assess, error_allowance, split_samples
from .bay_interlocks.service import assemble
from .gauge_recheck.service import (apply_corrections, corrections, decode_gauges,
                                    decode_rechecks, review)


class Workbench:
    def __init__(self, payload):
        self.payload = payload
        self.cutoff = instant(payload['cutoff'])
        self.rows, self.exceptions = snapshot(payload['tickets'], self.cutoff)
        self.gauges = decode_gauges(payload.get('gauges', []))
        rechecks, diagnostics = decode_rechecks(payload.get('rechecks', []))
        self.exceptions.extend(diagnostics)
        quota = payload.get('recheck_quota', 0)
        if type(quota) is not int or not 0 <= quota <= 1000:
            raise ValueError('复测名额须为 0–1000 的整数')
        self.recheck_quota = quota
        deltas, self.applied, diagnostics = corrections(self.rows, rechecks)
        self.exceptions.extend(diagnostics)
        if deltas:
            self.rows = apply_corrections(self.rows, deltas)
        self.split = split_samples(self.rows, self.cutoff)
        self.model = fit(self.split.train)
        self.audit = assess(self.model, self.split)
        self.audit['training_identity'] = training_identity(self.split.train)
        self.slack = error_allowance(self.model, self.split)
        self.source_hash = signature(payload)

    @classmethod
    def fixture(cls):
        return cls(read_fixture())

    def preview(self, capacity=None, limit=None):
        capacity = SPEC['capacity'] if capacity is None else capacity
        limit = SPEC['limit'] if limit is None else limit
        if type(capacity) is not int or not 0 <= capacity <= 1000:
            raise ValueError('作业额度须为 0–1000 的整数')
        if isinstance(limit, bool) or not isinstance(limit, (float, int)) or not isfinite(limit) or limit < 0:
            raise ValueError('业务阈值须为有限非负数')
        if SPEC['kind'] == 'probability' and limit > 1:
            raise ValueError('概率阈值不得大于 1')
        result = assemble(self.split.pending, self.model, capacity, float(limit), self.slack)
        recheck = {'quota': self.recheck_quota, 'held': [], 'orders': [], 'backlog': [],
                   'applied': self.applied}
        settled = {item['batch'] for item in self.applied}
        if self.gauges or any(row.gauge for row in self.split.pending):
            result, section = review(self.split.pending, self.model, capacity, float(limit),
                                     self.slack, self.gauges, settled, self.recheck_quota, result)
            recheck.update(section)
        units = sum(row['units'] for row in result)
        overhead = 2 * len({row['group'] for row in result if row['units']}) if SPEC['code'] == '2013' else 0
        plan = {'name': SPEC['name'], 'algorithm': SPEC['algorithm'], 'target': SPEC['target'], 'unit': SPEC['unit'],
                'cutoff': self.cutoff.isoformat(), 'source_hash': self.source_hash, 'audit': self.audit,
                'capacity': capacity, 'limit': float(limit), 'allocated': units, 'overhead': overhead, 'resource_use': units + overhead,
                'quarantined': len(self.exceptions), 'recheck': recheck, 'rows': result}
        return plan, signature(plan)

    def incident(self, ticket):
        row = next((row for row in self.split.pending if row.ticket == ticket), None)
        if row is None:
            raise LookupError('没有该待处理单据')
        outcome = asdict(predict(self.model, row))
        return {'id': row.ticket, 'group': row.group, 'received': row.received.isoformat(),
                'revision': row.revision, 'measurements': dict(zip(SPEC['features'], row.readings)),
                'model': outcome, 'sensitivity': local_probe(self.model, row)}

    def compare(self, capacity=None, limit=None):
        usual, _ = self.preview()
        adjusted, fingerprint = self.preview(capacity, limit)
        return {'fingerprint': fingerprint, 'comparison': compare(usual, adjusted)}

    def data_profile(self):
        return {'accepted': len(self.rows), 'excluded': self.exceptions, 'cutoff': self.cutoff.isoformat(),
                'features': describe(self.model.frame)}
