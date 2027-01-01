# Spec Delta

## Purpose

Defines the published catalog format so PS5 Payload Manager can show each
payload's title, description and icon and keep installed copies linked to it.

## ADDED Requirements

### Requirement: Catalog follows the Payload Manager format
The published catalog SHALL be an object with a top-level `name` and a
`payloads` array. Each item SHALL carry `id`, `name`, `filename`, `url`,
`version`, `last_update` and `checksum`, plus `description` and `category` when
set. It SHALL NOT carry a `title` field.

#### Scenario: Mirror with a title
- **WHEN** a visible mirror with identifier `ps5-bar-tool-all` and title
  `PS5 Bar Tool - All` is published
- **THEN** its item SHALL have `id` `ps5-bar-tool-all` and `name`
  `PS5 Bar Tool - All`

#### Scenario: Mirror without a title
- **WHEN** a visible mirror has no title
- **THEN** its item's `name` SHALL equal its `id`

### Requirement: Payload ids are valid, unique and stable
Every item's `id` SHALL consist only of `[a-z0-9._-]`, SHALL be unique across
visible and hidden mirrors, and SHALL NOT change after the mirror is created.

#### Scenario: Id survives later changes
- **WHEN** a mirror's title, source, file, icon or version changes
- **THEN** its `id` SHALL stay the same

### Requirement: Existing catalogs are converted without losing identity
The system SHALL read catalogs written before ids existed. It SHALL derive each
id from the item's previous `name` with Payload Manager's own rule, so that
installed copies, favorites and autoload entries stay linked.

#### Scenario: Legacy item is converted
- **WHEN** a legacy item with `name` `onionHEN` and no `id` is loaded and the
  catalog is next written
- **THEN** the item SHALL have `id` `onionhen` and `name` `onionHEN`, and its
  `filename` SHALL be unchanged

#### Scenario: Converted catalog is stable
- **WHEN** a converted catalog is loaded and written again without changes
- **THEN** the written content SHALL be identical

### Requirement: README uses display names
The generated README table SHALL list each visible mirror under its display
name.

#### Scenario: README row for a titled mirror
- **WHEN** the README is generated for a mirror with a title
- **THEN** its row SHALL show the title rather than the identifier
