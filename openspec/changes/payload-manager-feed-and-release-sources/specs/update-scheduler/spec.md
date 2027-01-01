# Spec Delta

## ADDED Requirements

### Requirement: Report mirrors that need attention
The scheduler status SHALL list each mirror from the last completed run that
could not be updated or whose file could not be identified, with its name and
the reason. Each run SHALL replace the previous list.

#### Scenario: A mirror's file was renamed upstream
- **WHEN** a run completes and one mirror's file could not be identified
- **THEN** the status SHALL list that mirror and the reason, and the run
  summary SHALL state how many mirrors need attention

#### Scenario: Problem is resolved
- **WHEN** a later run completes without problems
- **THEN** the status SHALL list no mirrors needing attention
