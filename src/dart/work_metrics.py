"""Observed execution work, including late/losing attempts; not energy estimates."""
import numpy as np


def summarize(records, policy, duration):
    prefix_ms = local_ms = nonwinning_ms = helper_ms = payload = 0
    recovery_count = timely_remote_recovery = unknown_helper = cancelled = 0
    capacity_full = capacity_suffix = admission_full = 0
    waits = []
    for r in records:
        prefix = r.get('prefix_attempt', {})
        if 'ended' in prefix:
            prefix_ms += (prefix['ended'] - prefix['started']) * 1000
        for a in [prefix] + r['attempts']:
            if a.get('queued_at') is not None and 'started' in a:
                waits.append(max(0, a['started'] - a['queued_at']) * 1000)
        remote_timely = any(a['path'] == 'remote' and a.get('prediction') is not None
                            and a['ended'] <= r['deadline'] for a in r['attempts'])
        for a in r['attempts']:
            if a['path'] == 'local':
                cancelled += bool(a.get('skipped'))
                cost = a.get('compute_ms', 0) or 0
                local_ms += cost
                if 'compute_ms' in a:
                    capacity_full += a.get('execution_kind') == 'full_capacity'
                    admission_full += a.get('execution_kind') == 'full_admission'
                    capacity_suffix += a.get('execution_kind') == 'suffix_capacity'
                if policy != 'local' and 'compute_ms' in a and a.get('execution_kind') not in ('full_capacity', 'full_admission'):
                    recovery_count += 1
                    timely_remote_recovery += remote_timely
                    if r['winner'] != 'local':
                        nonwinning_ms += cost
            else:
                if a.get('compute_ms') is None:
                    unknown_helper += 1
                else:
                    helper_ms += a['compute_ms']
        payload += r.get('activation_payload_bytes', 0)
    n = len(records)
    return {'source_execution_ms': prefix_ms + local_ms,
            'source_execution_ms_per_submission': (prefix_ms + local_ms) / n if n else None,
            'prefix_execution_ms': prefix_ms, 'local_execution_ms': local_ms,
            'executed_local_continuations': recovery_count,
            'admission_full_executions': admission_full,
            'capacity_full_executions': capacity_full, 'capacity_suffix_executions': capacity_suffix,
            'continuations_with_observed_timely_remote_result': timely_remote_recovery,
            'nonwinning_continuation_ms': nonwinning_ms, 'cancelled_local_jobs': cancelled,
            'observed_helper_compute_ms': helper_ms, 'unknown_helper_attempts': unknown_helper,
            'attempted_activation_payload_bytes': payload,
            'local_queue_wait_p95_ms': float(np.percentile(waits, 95)) if waits else None,
            'timely_completions_per_arrival_second': sum(r['status'] == 'completed' and r['completion'] <= r['deadline'] for r in records) / duration,
            'scope': 'Host-return execution durations, not pure GPU busy time or energy; payload excludes framing/retransmissions; timely remote redundancy is hindsight only.'}
