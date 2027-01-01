# Spec Delta

## MODIFIED Requirements

### Requirement: Report pending publish status
The system SHALL report whether there are uncommitted changes to the tracked
mirror data files waiting to be published.

#### Scenario: Pending changes detected
- **WHEN** a client requests git status while publishing is enabled and the
  tracked data files (`payloads.json`, `icons.json`, `README.md`) have
  uncommitted changes
- **THEN** the system SHALL report publishing as enabled and pending as true

#### Scenario: No pending changes
- **WHEN** a client requests git status while publishing is enabled and the
  tracked data files have no uncommitted changes
- **THEN** the system SHALL report pending as false

### Requirement: Hidden mirrors are never published
The system SHALL exclude hidden-mirror storage from every commit and push,
so hidden mirrors remain local-only.

#### Scenario: Hidden mirror data is not staged
- **WHEN** a git publish (manual or automatic) runs
- **THEN** the system SHALL stage and commit only `payloads.json`,
  `icons.json` and `README.md`, and SHALL NOT stage, commit, or push the
  hidden-mirrors file or the hidden-icons file

## ADDED Requirements

### Requirement: Publishing works before any icon exists
The system SHALL publish the remaining data files normally when no icon catalog
has been created yet.

#### Scenario: No icon catalog on disk
- **WHEN** a publish runs while `icons.json` does not exist
- **THEN** the system SHALL commit and push the other changed data files
  without an error
