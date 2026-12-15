# Learning engine

Selecting a unit atomically creates the missing learner/word Magnets and records their Initial status. Existing Magnets reactivate with their last status and exposure count. The current status is the history entry with the highest ID, matching the Flask application. Selecting and deselecting a unit can be repeated safely.

| ID | Status | How it is recorded |
| --- | --- | --- |
| 1 | Initial | Automatically when the first Magnet history is created |
| 2 | Not Learned | Learner marks an active Magnet |
| 3 | Review | Learner marks an active Magnet |
| 4 | Learned | Learner marks an active Magnet |

The same status applied again returns the current state without appending another transition. Real changes remain in the history. Deselecting a unit hides its Magnets from active vocabulary and study queues, while the history and progress events remain readable by their owner.

## Weighted ordering

For each selected Magnet, draw an independent uniform `U` between zero and one and calculate `weight = status_id + exposures × 0.1`. The legacy PostgreSQL query sorted `U^(1/weight)` ascending. The new pure scheduler sorts `log(U)/weight` ascending, which preserves the ordering and avoids loss of precision for very large exposure counts. A zero draw sorts first and equal scores break by Magnet ID. Given equal draws, lower status IDs and lower exposure counts come first. Randomness is injectable for deterministic tests.

A session freezes up to 500 ordered Magnet IDs for 24 hours. Candidate selection is capped at 10,000 active Magnets per learner. Queues read current vocabulary and status while omitting inactive entries. Newly activated Magnets enter a freshly generated queue. Progress counts the statuses of active Magnets and retains separate historical totals. The service gathers candidates and paginates results independently of the ordering function, so a future scheduling change can be introduced with a separate product decision and tests.

```mermaid
flowchart LR
  A[Select unit] --> B[Initialize missing Magnets]
  B --> C[Start study session]
  C --> D[Weighted queue]
  D --> E[Reveal word]
  E --> F[Record one exposure UUID]
  E --> G[Play pronunciation]
  E --> H[Choose learning status]
  H --> I[Append changed status]
  I --> J[Next word]
```

An intentional reveal creates a UUID. The database uniquely records that UUID for the Magnet and increments the counter in the same transaction. Retrying the UUID returns the existing counter. Status changes, playback, and provider requests do not create exposure events. The signed 64-bit counter saturates at its maximum value.
