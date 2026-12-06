## ADDED Requirements

### Requirement: Unified trip visibility
The workspace MUST show authorized trips from both flows and open each trip in its corresponding form.

#### Scenario: COMP-004 Trips share a carrier
- **WHEN** an operator filters trips by a carrier associated with both flows
- **THEN** authorized historical and native trips for the carrier appear under one filter option
- **AND** selecting a trip opens its corresponding form

### Requirement: Active trip indicators
The workspace MUST use planned dates consistently and distinguish outstanding delivery from delivered trips awaiting closure.

#### Scenario: COMP-005 Delivery is recorded before closure
- **WHEN** a native trip has been delivered while its proof is still pending
- **THEN** the row shows the actual delivery time and pending POD count
- **AND** the trip no longer counts as overdue for delivery
