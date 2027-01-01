# Spec Delta

## MODIFIED Requirements

### Requirement: Public raw payloads feed
The system SHALL serve the exact on-disk `payloads.json` file at a stable,
unauthenticated URL, open to cross-origin requests, so external consumers can
read the mirror feed without going through the management API.

#### Scenario: Public feed is reachable without credentials
- **WHEN** a client requests the raw payloads feed, with or without
  credentials, while authentication is enabled
- **THEN** the system SHALL return the current `payloads.json` file contents
  with `Access-Control-Allow-Origin: *`

#### Scenario: Public feed reflects the same data as the management API
- **WHEN** the stored mirror data changes
- **THEN** subsequent requests to the raw payloads feed SHALL reflect the
  updated data for all visible mirrors, in the format defined by the
  `payload-manager-feed` capability

### Requirement: Add a mirror
The system SHALL allow adding a new mirror by resolving a release source URL,
downloading the selected asset, and persisting the derived metadata,
optionally paired with a caller-supplied `title`, `category` and/or `icon`.

#### Scenario: Successful add
- **WHEN** a client submits a new mirror with a valid, not-yet-mirrored
  source URL
- **THEN** the system SHALL resolve the latest release, download the
  selected asset, persist a new mirror record, and return it

#### Scenario: Duplicate source and candidate is rejected
- **WHEN** a client submits a source URL that resolves to the same source
  AND the same selected candidate (asset name, and extracted member name
  when applicable) as an existing mirror
- **THEN** the system SHALL reject the request without creating a new
  mirror or modifying the existing one, with an error identifying the
  source and the conflicting asset/file

#### Scenario: Same source with a different candidate is allowed
- **WHEN** a client submits a source URL that already has an existing
  mirror, but resolves (via an explicit `asset_name`/`extract_file` choice
  or auto-selection) to a different candidate than any existing mirror from
  that source
- **THEN** the system SHALL create a new, separate mirror for that source
  and candidate, without rejecting the request as a duplicate

#### Scenario: Ambiguous release requires a candidate choice
- **WHEN** a client submits a source URL whose latest release has more than
  one plausible asset or extractable file, without specifying which to use
- **THEN** the system SHALL reject the request with the list of candidate
  choices, and SHALL NOT persist a new mirror

#### Scenario: Add request includes a title
- **WHEN** a client submits a new mirror with a non-empty `title`
- **THEN** the system SHALL persist that `title` on the created mirror
  record, derive its `name` from the title (rather than the source repo
  name), and return the created record in the response

#### Scenario: Add request's title slug collides with an existing mirror
- **WHEN** a client submits a new mirror with a `title` whose derived slug
  matches an existing mirror's `name`
- **THEN** the system SHALL reject the request without creating a new
  mirror, the same way a duplicate source is rejected

#### Scenario: Add request includes a category
- **WHEN** a client submits a new mirror with a non-empty `category`
- **THEN** the system SHALL persist that `category` on the created mirror
  record and return it in the response

#### Scenario: Add request omits a category
- **WHEN** a client submits a new mirror without a `category`
- **THEN** the system SHALL create the mirror with no stored category

#### Scenario: Add without a title collides with an existing name
- **WHEN** a client submits a new mirror without a `title` and the name derived
  from its repo is already used, e.g. a second repo called `ps5-app-dumper`
- **THEN** the system SHALL reject the request without creating a mirror and
  SHALL tell the user to set a distinct title

### Requirement: Update a single mirror
The system SHALL allow re-checking a single mirror against its source and
persisting any new release data.

#### Scenario: Update finds a newer release
- **WHEN** a client requests an update for an existing mirror whose source
  has a newer release than the one currently stored
- **THEN** the system SHALL download the new asset, update the mirror's
  stored metadata, and report that it was updated

#### Scenario: Update finds no change
- **WHEN** a client requests an update for an existing mirror whose source
  has no newer release
- **THEN** the system SHALL leave the mirror's stored metadata unchanged and
  report that it was not updated

#### Scenario: Update for an unknown mirror
- **WHEN** a client requests an update for a mirror name that does not exist
- **THEN** the system SHALL reject the request without persisting any
  change

#### Scenario: Update cannot identify the file
- **WHEN** a client requests an update and the mirror's file cannot be
  identified upstream
- **THEN** the system SHALL leave the mirror unchanged and report it as needing
  attention, distinguishable from being up to date

## REMOVED Requirements

### Requirement: Edit a mirror renames it when its title changes
**Reason**: A mirror's `name` is its permanent published id.
**Migration**: Replaced by "Edit a mirror keeps its identifier". Clients keep
using the same `name` after a title edit.

## ADDED Requirements

### Requirement: Edit a mirror keeps its identifier
The system SHALL allow updating a mirror's `title`, `category` and `icon` via the
edit endpoint without changing its `name`. When a mirror's source URL is changed,
the same source-and-candidate duplicate check used by add SHALL apply against
every *other* mirror.

#### Scenario: Edit request changes the title
- **WHEN** a client edits an existing mirror with a new `title`
- **THEN** the system SHALL return the updated record, still addressable at the
  same `name`

#### Scenario: Edit changes source to one already mirrored with the same candidate
- **WHEN** a client edits an existing mirror's source URL to a value that
  resolves to the same source AND same selected candidate as a *different*
  existing mirror
- **THEN** the system SHALL reject the request without modifying either
  mirror's stored record or on-disk file

#### Scenario: Edit changes source to one already mirrored with a different candidate
- **WHEN** a client edits an existing mirror's source URL to a value that
  resolves to a source already used by a different mirror, but to a
  different candidate than that other mirror
- **THEN** the system SHALL apply the edit, allowing the two mirrors to
  share the same source with different candidates

#### Scenario: Edit request changes the category
- **WHEN** a client edits an existing mirror with a new `category` value
- **THEN** the system SHALL persist that `category`, replacing any
  previously stored value, independent of any other field changed in the
  same request

#### Scenario: Edit request clears the category
- **WHEN** a client edits an existing mirror with an empty `category`
- **THEN** the system SHALL remove that mirror's stored category
