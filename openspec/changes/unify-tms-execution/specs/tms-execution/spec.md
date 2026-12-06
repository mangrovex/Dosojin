## ADDED Requirements

### Requirement: Shared execution models
The system MUST store events, incidents and proof of delivery in the three shared TMS models, with exactly one order flow per record and consistent company, trip and order relationships.

#### Scenario: COMP-001 Both flows use the shared registry
- **WHEN** an operator registers execution for a native order or a provider order
- **THEN** its execution records use `tms.event`, `tms.incident` and `tms.pod`
- **AND** a native stop event retains its arrival or departure timestamp effect

### Requirement: Proof of delivery gates
The system MUST preserve the evidence requirements of the corresponding delivery flow before closure.

#### Scenario: COMP-002 Native delivery
- **WHEN** a delivered native trip has no accepted POD with evidence
- **THEN** the trip cannot close
- **AND** it can close once its orders have accepted proof

#### Scenario: COMP-003 Provider delivery
- **WHEN** a provider trip has arrived and a service order has no validated POD for that trip
- **THEN** the trip cannot close
- **AND** complete deliveries require signature and mandatory checklist items, while partial or rejected deliveries require exception approval
