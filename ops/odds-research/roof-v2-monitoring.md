# Routine-v2 roof-shadow integrity compatibility correction

The authorised refresh `47501351698` successfully certified and published the
unchanged-model release `weekly-routine-47501351698-1`; authenticated acceptance
passed all nine workspaces. The optional roof monitor separately failed closed.

The monitor compared each checksum to the complete `{sha256, bytes}` record used
by the routine-v2 manifest, instead of its checksum member. Every valid record
therefore compared unequal. This was not a forecast corruption or failed serving
admission: the core validator already checked those hashes and sizes correctly.

The narrow correction supports the existing legacy checksum maps and routine-v2
records, verifies checksum and byte count, and rejects symlinks/path traversal.
No validation is skipped. Tests reject changed contents and incorrect byte counts.
A real isolated replay of the new routine bundle produced 86 labelled point pairs
and 172 probability-shadow rows using the immutable models/calibrators. Nothing
was fitted, promoted, selected, settled or published by that isolated test.

The previous 172 frozen probability rows remain byte-identical. The correction
needs green research CI before integration; it does not change roof eligibility,
point forecasts, probability methods, bookkeeping, the approved bookmaker YAML
pin, production or main. This is monitoring compatibility, not another roof study.
