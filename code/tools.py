import sqlite3
from pathlib import Path


class EvidenceStore:
    def __init__(self, root):
        self.root = Path(root)
        self.con = {}
        for name in ['case_scopes', 'ads', 'delivery_report', 'outcome_reports',
                     'secondary_reports', 'ab_tests', 'ad_limits', 'video_segment_metrics']:
            self.con[name] = sqlite3.connect(self.root / 'dataset' / f'{name}.sqlite')
            self.con[name].row_factory = sqlite3.Row

    def rows(self, db, sql, args=()):
        return [dict(row) for row in self.con[db].execute(sql, args).fetchall()]

    def scopes(self, case_id):
        return self.rows('case_scopes', 'SELECT * FROM case_scopes WHERE case_id=? ORDER BY scope_id', (case_id,))

    def ads(self, campaign_id):
        return self.rows('ads', "SELECT * FROM ads WHERE campaign_id=? AND ad_source='campaign' ORDER BY ad_id", (campaign_id,))

    def ad(self, ad_id):
        rows = self.rows('ads', 'SELECT * FROM ads WHERE ad_id=?', (ad_id,))
        return rows[0] if rows else None

    def deliveries(self, scope_id, ad_id, cutoff):
        return self.rows('delivery_report', 'SELECT * FROM delivery_report WHERE scope_id=? AND ad_id=? AND delivery_date<=? ORDER BY delivery_date,delivery_id', (scope_id, ad_id, cutoff))

    def latest(self, db, table, idcol, idval, metriccol, metric, asof):
        rows = self.rows(db, f'SELECT * FROM {table} WHERE {idcol}=? AND {metriccol}=? AND reported_on<=? ORDER BY reported_on DESC LIMIT 1', (idval, metric, asof))
        return rows[0] if rows else None

    def outcome(self, delivery_id, event, asof):
        return self.latest('outcome_reports', 'outcome_reports', 'delivery_id', delivery_id, 'event', event, asof)

    def secondary(self, delivery_id, metric, asof):
        return self.latest('secondary_reports', 'secondary_reports', 'delivery_id', delivery_id, 'metric', metric, asof)

    def limits(self, scope_id, ad_id, cutoff):
        return self.rows('ad_limits', 'SELECT * FROM ad_limits WHERE scope_id=? AND ad_id=? AND effective_on<=? AND reported_on<=? ORDER BY effective_on DESC,reported_on DESC', (scope_id, ad_id, cutoff, cutoff))

    def comparisons(self, delivery_ids, cutoff):
        if not delivery_ids:
            return []
        marks = ','.join('?' * len(delivery_ids))
        return self.rows('ab_tests', f'SELECT * FROM ab_tests WHERE delivery_id IN ({marks}) AND reported_on<=? ORDER BY comparison_id,arm_id', tuple(delivery_ids) + (cutoff,))

    def segments(self, delivery_ids, cutoff):
        if not delivery_ids:
            return []
        marks = ','.join('?' * len(delivery_ids))
        return self.rows('video_segment_metrics', f'SELECT * FROM video_segment_metrics WHERE delivery_id IN ({marks}) AND reported_on<=? ORDER BY delivery_id,segment_start_ms', tuple(delivery_ids) + (cutoff,))

    def close(self):
        for connection in self.con.values():
            connection.close()
