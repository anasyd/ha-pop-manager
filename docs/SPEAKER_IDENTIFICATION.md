# Speaker identification for reminders

**Proposed work.** The current Whistle and Needle integration does not identify people by voice. Keep explicit recipient selection as the default.

## What the user should experience

“Remind Sam tomorrow at eight to water the plants” uses the named profile. “Remind me” can offer a name only if the person enrolled voluntarily and the audio is clear. Ask for the recipient whenever the result is uncertain. Read back the recipient, task and complete local date and time, including AM or PM. Wait for confirmation before scheduling. A cancellation, missing answer or timeout must leave every calendar and device unchanged.

## Implementation plan

1. Add an opt-in enrolment screen with consent, re-record and delete controls per person. Map each profile to an explicitly chosen calendar and phone. Allow speaker announcements to be disabled independently.
2. Benchmark a local speaker embedding model on the Home Assistant host alongside Whistle. Measure CPU, peak memory and extra latency before choosing the runtime. Reuse the command audio in memory. Skip wake tones and speaker playback. Never store raw audio by default.
3. Correlate the result with the same utterance, satellite and conversation. Expire it when the turn ends. Never use the previous speaker as a default. If Assist cannot provide that correlation, keep asking for the name.
4. Calibrate absolute confidence and separation from the second candidate on held-out samples. Return unknown for guests, overlapping voices, short clips, TV audio and uncertain matches. Ask privately where appropriate. Avoid reading private task details aloud in a shared room.
5. Treat voice similarity as a suggestion only. It grants no permissions, unlocks no devices and cannot authenticate a user. Protect local embeddings and backup access. Document deletion and backup retention before enabling enrolment.
6. Test with consenting users in quiet and noisy rooms, near and far from the speaker. Include people with similar voices, simultaneous requests, playback, restarts, revoked consent and missing notification routes. Measure mistaken assignments separately from missed matches. Verify the explicit-name flow with identification disabled.

## Acceptance checks

A wrong or uncertain guess must never silently select a recipient. No test should send a real notification until its recipient agrees. Verify cancellation, time-zone handling, retries, deduplication and profile deletion. Ship disabled until the privacy and accuracy review passes.
