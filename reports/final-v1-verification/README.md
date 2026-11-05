# Tuning-only verification of the frozen final runner

The Orin and Mac completed all twelve policy/condition combinations at the full planned request rate on tuning seed 9471. All 7,200 submissions were timely. Each variant matched local-only on correct-before-deadline rate in every tested condition and interruption phase. No comparable prediction disagreed with local-only. Scores and work totals were recomputed from the raw records. The runner checked each selected image and label against the expected seeded tuning-manifest sample and paired the arrival offsets across policies.

The proxy emitted both interruption and restoration events in the assigned trials. The reply-stall trials requested 500 ms holds on 34 adaptive, 35 eager DART and 35 reserved DART remote attempts. Other conditions had zero such attempts. Peak use was seven pending requests, five actual remote attempts and 9,633,792 combined activation bytes. All trials drained. The temporary helper was stopped.

The release guard rejected an evaluation command lacking the explicit release flag before creating any output. Constructed single-phase losses in each service metric failed the gate while the whole-trial scores were held equal. Both future session designs were checked in memory without loading evaluation records. No held-out manifest or image was needed.

This one-seed rehearsal verifies execution and scoring. The four evaluation seeds remain reserved. See the [protocol](../../docs/FINAL_EVALUATION_V1.md), [freeze and archive hashes](freeze-record.json) and [verified condition summaries](summary.json).
