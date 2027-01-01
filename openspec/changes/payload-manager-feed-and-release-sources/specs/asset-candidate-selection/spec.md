# Spec Delta

## MODIFIED Requirements

### Requirement: Unified candidate list across top-level assets and ZIP members
When resolving a release for add or edit, the system SHALL build a single
flattened list of plausible candidates consisting of every plausible
top-level release asset, plus (for any top-level asset that is a ZIP or RAR archive)
every plausible `.elf`/`.bin` member inside that archive.

#### Scenario: Release with multiple top-level assets
- **WHEN** a release has more than one plausible top-level asset (e.g. two
  `.elf` files, or an `.elf` and a `.zip`)
- **THEN** the system SHALL include every plausible top-level asset as a
  distinct candidate in the resolution result

#### Scenario: ZIP asset contributes its members as candidates
- **WHEN** a plausible top-level asset is a `.zip` file
- **THEN** the system SHALL inspect its contents and include each plausible
  `.elf`/`.bin` member inside it as a distinct candidate, associated with
  that parent asset

#### Scenario: RAR asset contributes its members as candidates
- **WHEN** a plausible top-level asset is a `.rar` file
- **THEN** the system SHALL treat it exactly like a `.zip` file, including
  automatic selection when it holds a single plausible member

#### Scenario: Archive cannot be read
- **WHEN** an archive is damaged, encrypted or in an unsupported variant
- **THEN** the system SHALL fail that operation with an error naming the
  archive, and SHALL leave stored mirrors unchanged

### Requirement: Automatic updates resolve deterministically from a stored candidate
Unattended update operations (scheduled updates, "update all", and a single
update triggered without an interactive choice) SHALL resolve the asset to
use from the mirror's previously stored candidate, ignoring differences that
consist only of a version or build hash, without prompting and without
re-applying a scoring heuristic.

#### Scenario: Stored candidate still present in a newer release
- **WHEN** an automatic update checks a mirror whose stored candidate
  (top-level asset identity, and member name if applicable) still exists in
  the latest release
- **THEN** the system SHALL select that exact candidate deterministically
  without scoring or prompting

#### Scenario: Stored candidate no longer present
- **WHEN** an automatic update checks a mirror whose stored candidate can no
  longer be found in any recent release (renamed or removed asset/member)
- **THEN** the system SHALL fail that mirror's update with an error message,
  reported through the existing update-result/notification path, and SHALL
  NOT fall back to guessing a different candidate

#### Scenario: Existing mirror with no previously recorded candidate
- **WHEN** an automatic update checks a mirror created before this
  capability existed and has no usable stored candidate
- **THEN** the system SHALL select an asset using the prior scoring
  heuristic exactly once, and SHALL persist that selection as the mirror's
  stored candidate so subsequent updates resolve deterministically

#### Scenario: Only version and build hash changed
- **WHEN** the stored asset is `OpenLeonidaMenu-v0.8.0-7f296527.elf` and a newer
  release offers `OpenLeonidaMenu-v0.8.1-f03d22a82.elf`
- **THEN** the system SHALL select the newer file and store it as the mirror's
  candidate

#### Scenario: Variants stay separate
- **WHEN** the stored asset is `OpenLeonidaMenu-v0.8.0-7f296527.elf` and a
  release offers only `OpenLeonidaMenu-v0.8.1-dd0eaef1b-base.elf`
- **THEN** the system SHALL NOT select the `-base` file

#### Scenario: Several files match
- **WHEN** no file has the exact stored name and more than one matches apart
  from version and build hash
- **THEN** the system SHALL NOT choose one and SHALL report the mirror as
  needing attention

## ADDED Requirements

### Requirement: Automatic updates fall back to recent releases
When the latest release does not contain the mirror's file, the system SHALL
search recent non-draft releases, newest first, and use the first that does. It
SHALL NOT replace a mirror's file with one from an older release.

#### Scenario: Latest release is another variant
- **WHEN** a mirror follows the `-base` file, the latest release `v0.8.1-menu`
  lacks it, and release `v0.8.1` contains it
- **THEN** the system SHALL update the mirror from `v0.8.1`

#### Scenario: Only older releases contain the file
- **WHEN** the file is found only in releases older than the mirrored one
- **THEN** the system SHALL keep the current file and report the mirror as
  needing attention

#### Scenario: Newer version without the file
- **WHEN** the latest release has a higher version number than the newest
  release containing the file
- **THEN** the system SHALL report the mirror as needing attention
