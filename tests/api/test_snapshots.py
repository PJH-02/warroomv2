from __future__ import annotations

from pathlib import Path

from tests.api.helpers import make_client, make_snapshot
from warroom.storage.snapshot_store import persist_snapshot


def test_latest_snapshot_routes_serve_persisted_snapshot_summary_and_export(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    snapshot = make_snapshot('snapshot-route')
    persist_snapshot(
        snapshot,
        preparation_metadata={
            'data_mode': 'live',
            'collector_sources_used': ['fred'],
            'fallback_reason': 'partial_live_coverage: KR_PACKET: official_or_release_items<3',
            'source_health': [
                {
                    'component_type': 'macro_source',
                    'component_id': 'fred',
                    'status': 'healthy',
                    'reason_code': None,
                    'retryable': False,
                    'checked_at': snapshot.built_at.isoformat(),
                    'success_count': 1,
                    'failure_count': 0,
                    'evidence_count': 2,
                }
            ],
        },
    )

    latest = client.get('/api/snapshots/latest')
    summary = client.get('/api/snapshots/latest/summary')
    export_text = client.get('/api/snapshots/latest/export')

    assert latest.status_code == 200
    assert latest.json()['snapshot_id'] == 'snapshot-route:snapshot'
    assert latest.json()['_preparation_metadata']['source_health'][0]['component_id'] == 'fred'

    assert summary.status_code == 200
    payload = summary.json()
    assert payload['snapshot_id'] == 'snapshot-route:snapshot'
    assert payload['source_health'][0]['component_id'] == 'fred'
    assert payload['coverage']['overall_status'] in {'verified', 'provisional', 'missing'}

    assert export_text.status_code == 200
    assert 'Source Health' in export_text.text
    assert 'fred: healthy' in export_text.text
