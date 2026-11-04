# Per-request scheduling v7: prospective paired tuning screen

Freeze before measurement. Use the November 4 controller profile, source fingerprint, and tuning-manifest hashes embedded in `configs/studies/admission-v7/screen.json`. Model costs are unchanged from that calibration. Use its combined controller overhead allowance, 6.923523480800174 ms, and guard 1.4427462647436162 ms. No parameter search or mid-screen adjustment is permitted.

Run 24 trials: six policies, two conditions, fresh seeds 7200/7201. Each trial lasts 60 seconds at 25 arrivals/s with 500 ms deadlines, giving 1,500 unique tuning images per trial and 36,000 total submissions. Pair images, arrival offsets, and fault windows within each condition/seed, and randomize policy order within each block. Reusing images across paired policies is intentional. The healthy and stalled conditions use the same seed; stalled trials hold replies 500 ms for arrivals in [12,36) seconds. This tests application-level response stalls, not physical disconnection.

Keep ResNet-50 FP32, layer-2 splitting, dynamic clocks, Orin 25 W mode 1, and Wi-Fi power saving off. Keep eight pending requests, eight actual remote attempts, 16 MiB combined reserved/retained activations, and one serialized local worker. Preloaded input images and model workspace remain outside the activation-accounting cap.

Fixed, adaptive, immediate, and DART share per-request scheduling, local fallback, pressure reserve three, early reserve three, and resume threshold one. Preserve fixed's 240 ms timer, adaptive's 120 ms initial timer, and DART's two-prefix reservation. Local-only and no-recovery retain their control behavior. Record scheduling overrides as part of the common safeguard, without claiming that baseline timers alone determine execution.

Audit all reports, checksums, exact configuration, paired inputs, exactly-once outcomes, cleanup, resource peaks, execution errors, prediction agreement, and helper availability. Record read-only thermal/clock telemetry. An infrastructure or source failure stops the run; retain incomplete evidence and investigate before resuming. Valid negative outcomes are never replaced or excluded. Complete every valid policy comparison even if an earlier DART case fails.

The unchanged gate requires DART to match or exceed local-only in both correct-before-deadline rate J and timely completion in all four paired condition/seed cases. Rejections and expirations count as losses. Source execution savings are secondary. Two seeds are a screening check, not proof of equivalence or a hard guarantee. No confirmation or held-out run starts as part of this screen. A qualifying screen supports proposing fresh-seed confirmation; a failure remains a negative result requiring analysis.

The frozen 35,000-image held-out evaluation partition stays untouched. Earlier v5/v6 failures and November 4 short diagnostic runs remain separate evidence.
