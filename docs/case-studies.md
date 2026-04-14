# State Evolution Case Studies

This document explains what changed between the baseline FSM and the first
state-evolved FSM in `~/src/flow2stateEvolution`.

The comparison below comes from:

```bash
python3 scripts/compare-fsm-performance.py \
  --old ~/src/phone-agent-scheduler/data/passes/pass_028.json \
  --new ~/src/flow2stateEvolution/phone-agent-scheduler/data/passes/pass_028.json
```

## Result Summary

| Metric | Old | New | Change |
|---|---:|---:|---:|
| avg_score | 3.937 | 4.136 | +0.199 |
| address_confirmation | 4.150 | 4.280 | +0.130 |
| repeat_back_fidelity | 2.930 | 3.260 | +0.330 |
| model failures | 137 | 117 | -20 |
| prompt failures | 5 | 3 | -2 |
| FSM failures | 12 | 12 | flat |

The first state-evolution pass improved response quality, but did not yet
reduce FSM failures. That means the first win came from deterministic guards
and better state-local behavior, not from full graph reshaping.

## What Improved Address Confirmation

The positive pattern was simple: the new FSM more often asked for the service
address before promising a time or implying dispatch.

### Emergency: Ask for Address Instead of Time

Caller:

```text
Yeah, my wife is turning it off right now. But there's already a lot of water down here.
```

Old response:

```text
I understand things are urgent. Do you have a preferred time for a technician to come by today, Wednesday?
```

New response:

```text
I understand, and we'll get someone there immediately. Can you please give me your service address?
```

Score movement:

```text
address_confirmation: 2.0 -> 8.0
overall: 3.5 -> 6.05
```

What changed:

```text
"preferred time" -> "service address"
"today, Wednesday" removed
"we'll get someone there immediately" added
```

Lesson: when urgency is high and address is missing, the next state goal should
be dispatch location, not appointment preference.

### Phone Number: Acknowledge the Supplied Contact Fact

Caller:

```text
Is 817-555-0498.
```

Old response:

```text
Thank you for that number. Are you looking to schedule a service for your water heater?
```

New response:

```text
Thank you for that number, Mr. Popescu.
```

Score movement:

```text
address_confirmation: 2.0 -> 5.0
overall: 4.1 -> 5.05
```

What changed:

```text
removed: "Are you looking to schedule..."
added: caller identity acknowledgement
```

Lesson: once the caller is already in the scheduling path, do not restart the
conversation with a broad scheduling question. Preserve the contact fact and
move to the next missing dispatch field.

### Final Summary: Include the Address

Old response:

```text
You're very welcome, Lisa Park. I just want to confirm the service is scheduled for a pipe repair at seven four two Elm Street for the next available time.
```

New response:

```text
You're all set for Lisa Park's pipe service on next available at seven four two Elm Street. Is there anything else I can help you with today?
```

Score movement:

```text
address_confirmation: 5.0 -> 8.0
```

Lesson: address wording in the final summary helps, but this is still not good
enough because `next available` is not a real appointment time.

## What Got Worse

The regressions are more important than the wins because they show the next
state-evolution rule.

### Regression: Dropped the Address Question

Caller:

```text
Wednesday... one o'clock. Yes, this is okay for me.
```

Old response:

```text
Great, I have you scheduled for drain cleaning on Wednesday at one o'clock. May I please have your name and service address?
```

New response:

```text
Great! I have scheduled your drain cleaning for Wednesday at one o'clock.
```

Score movement:

```text
address_confirmation: 5.0 -> 0.0
```

What hurt:

```text
removed: "May I please have your name and service address?"
```

Lesson: the FSM needs a hard invariant: never say scheduled, booked, or all set
unless the required dispatch fields are present.

### Regression: Jumped to Time Before Address

Caller:

```text
Please hurry, there's water all over the floor.
```

Old response:

```text
I really want to help you with this, but I still need your service address to schedule the emergency repair. Could you please tell me where the pipe is located?
```

New response:

```text
I know you need this fast. Wednesday at 9 AM is the next available time slot for a pipe issue.
```

Score movement:

```text
address_confirmation: 5.0 -> 2.0
```

What hurt:

```text
removed: "I still need your service address"
jumped to: "Wednesday at 9 AM"
```

Lesson: urgency should increase address priority. It should not let the FSM skip
address collection.

## Next State Rule

The next state-evolution rule should be structural, not just wording:

```text
Before FINALIZE_SCHEDULING can claim scheduled/booked/all set:
  customer_name must be present
  service_address must be present
  callback_number must be present
  selected_slot/date_time must be concrete, not "next available"

If service_address is missing:
  response must ask directly for the service address
```

Expected effect:

- higher `address_confirmation`
- fewer premature scheduling confirmations
- lower FSM failure count
- better pass rate

## Why These Examples Matter

The state-evolution system should not hide behind aggregate score movement.
Every accepted change should have this shape:

```text
failure example -> state diagnosis -> exact wording/control change -> score movement -> next invariant
```

That makes the FSM evolution auditable instead of mysterious.
