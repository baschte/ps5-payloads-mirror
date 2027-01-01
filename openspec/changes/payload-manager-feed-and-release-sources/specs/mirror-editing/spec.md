# Spec Delta

## MODIFIED Requirements

### Requirement: Edit an existing mirror's source URL
The system SHALL allow changing a mirror's source URL, re-resolving the
release and selected asset the same way a new mirror is added.

#### Scenario: Source URL change re-resolves and replaces in place
- **WHEN** a user edits an existing mirror and supplies a new source URL
- **THEN** the system SHALL resolve the new URL's repo, fetch its latest
  release, determine the candidate asset/file exactly as it would for adding
  a new mirror
- **AND** the system SHALL overwrite the existing mirror's release fields
  (filename version and extension, url, source, source_direct, version,
  checksum, asset_pattern, extract_file) at its current position in the
  payload list, rather than appending a new entry

#### Scenario: Editing to a URL that changes the derived name
- **WHEN** a user edits an existing mirror's source URL to a different
  repository
- **THEN** the system SHALL replace the item at its original list position
  with the newly resolved data, keeping the mirror's `name`

#### Scenario: Source URL change preserves manual sort order and hidden status
- **WHEN** a user edits an existing mirror's source URL, causing its fields
  to be rebuilt and replaced
- **THEN** the system SHALL carry over that mirror's existing `sort_order`
  and hidden status onto the rebuilt record, unchanged
- **AND** the system SHALL NOT reset the mirror's position in the manually
  chosen ordering or change whether it is hidden, purely as a side effect of
  the source URL edit

### Requirement: Switch a mirror's chosen asset/file without changing its source URL
The system SHALL allow changing which asset or archive member a mirror tracks
while its source URL stays unchanged, and SHALL provide a read-only way to
list the current source's candidates on demand so this choice can be made
before submitting an edit.

#### Scenario: Asset switch with an unchanged source URL
- **WHEN** a user edits an existing mirror and supplies a different
  `asset_name` (and/or `extract_file`) while leaving the source URL the same
- **THEN** the system SHALL re-fetch that source's latest release, resolve
  the newly specified candidate, and re-download/re-extract it as needed
- **AND** the system SHALL NOT change the mirror's `source` field

#### Scenario: Switching away from a ZIP-derived asset clears the stale member selection
- **WHEN** a user switches a mirror from a ZIP- or RAR-derived asset to a
  non-archive asset (with the source URL unchanged)
- **THEN** the system SHALL clear the mirror's previously stored
  `extract_file`, since it no longer applies to the newly selected asset

#### Scenario: Listing candidates for the current source without editing
- **WHEN** a user requests the candidate list for an existing mirror's
  current (unchanged) source
- **THEN** the system SHALL re-fetch that source's latest release and return
  its full flattened candidate list without persisting any change to the
  mirror

### Requirement: Edit an existing mirror's title without re-resolving the source
The system SHALL allow updating a mirror's `title` without contacting any
external release/source when the source URL is unchanged, the same way
`description`-only edits are handled today. Changing `title` SHALL NOT change
the mirror's `name`, `filename` or `url`.

#### Scenario: Title-only edit is a local patch
- **WHEN** a user edits only the `title` of an existing mirror
- **THEN** the system SHALL update the stored `title` for that item in place,
  SHALL leave its `name`, `filename` and file on disk unchanged, and SHALL NOT
  perform any network request to the mirror's source

#### Scenario: Title edit combined with an asset/file switch
- **WHEN** a user edits an existing mirror's `title` at the same time as
  switching its `asset_name` and/or `extract_file` (source URL unchanged)
- **THEN** the system SHALL persist the new `title` alongside the re-resolved
  asset data, without the title edit itself triggering any extra network
  request beyond what the asset switch already requires

### Requirement: Set a mirror's title when adding it
The system SHALL allow specifying an optional `title` when adding a new
mirror. When a `title` is given, the mirror's `name` SHALL be derived from
it (see "Deriving a mirror's name from its title") instead of from the
source repo name; when no `title` is given, both are derived from the source
repo name.

#### Scenario: Add with an explicit title
- **WHEN** a user adds a new mirror and supplies a `title`
- **THEN** the system SHALL store that `title` on the new mirror record and
  SHALL derive the mirror's `name` (and thus `filename`) from the title
  instead of from the source repo name

#### Scenario: Add without a title
- **WHEN** a user adds a new mirror from a repo called `My-Tool` without
  supplying a `title`
- **THEN** the system SHALL create the mirror with the `name` `my-tool` and the
  display name `My-Tool`

## REMOVED Requirements

### Requirement: Renaming a mirror when its title changes
**Reason**: `name` is published as the payload's permanent id. Renaming it would
detach installed copies, favorites and autoload entries in Payload Manager.
**Migration**: The title is published as the display name, so editing it is
enough. To get a different id, remove the mirror and add it again.

### Requirement: Title-driven rename rejects a colliding name
**Reason**: Title edits no longer change `name`, so they cannot collide.
**Migration**: None needed. Collisions are still rejected when adding a mirror.
