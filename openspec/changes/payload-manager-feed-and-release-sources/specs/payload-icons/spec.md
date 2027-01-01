# Spec Delta

## Purpose

Lets users give each mirror an image and publishes it in the separate icon
catalog that PS5 Payload Manager reads, within that format's limits.

## ADDED Requirements

### Requirement: Set an icon from a file, URL or GitHub user
The system SHALL accept a mirror icon as an uploaded image, an HTTP(S) image
URL, a GitHub file link, or `@user` for a GitHub avatar.

#### Scenario: Uploaded image
- **WHEN** a user uploads a supported image for a mirror and saves
- **THEN** the system SHALL store it as that mirror's icon

#### Scenario: Image URL
- **WHEN** a user enters an HTTP(S) URL of a supported image and saves
- **THEN** the system SHALL fetch the image once and store a copy as that
  mirror's icon, so it keeps working if the URL later disappears

#### Scenario: GitHub user
- **WHEN** a user enters `@jamesst20` as the icon
- **THEN** the system SHALL use that GitHub user's avatar as the icon

#### Scenario: Unusable source
- **WHEN** the source cannot be fetched, is not a supported image, or exceeds
  the input limit
- **THEN** the system SHALL reject the request with a reason and leave the
  mirror unchanged

### Requirement: Icons are normalised to the format's limits
Stored icons SHALL be base64 PNG, JPEG or SVG data URIs of at most 12,288
characters. Raster images SHALL be scaled to fit 128x128 pixels, keeping their
aspect ratio. Other raster formats, including WebP, SHALL be converted.

#### Scenario: Large WebP image
- **WHEN** a user sets a 1024x1024 WebP image
- **THEN** the stored icon SHALL be a PNG or JPEG within the limits

#### Scenario: Oversized SVG
- **WHEN** a user sets an SVG that exceeds the character limit
- **THEN** the system SHALL reject it and suggest using a PNG

### Requirement: Icon changes are local metadata edits
Setting, replacing or removing an icon SHALL NOT re-download the payload or
contact its release source. Omitting the icon in an edit SHALL leave it
unchanged, and an empty value SHALL remove it.

#### Scenario: Removing an icon
- **WHEN** a user removes a mirror's icon
- **THEN** the mirror SHALL no longer reference an icon and its payload file
  SHALL be unchanged

#### Scenario: Icon survives updates and edits
- **WHEN** a mirror with an icon is updated to a new release or its source is
  edited without an icon value
- **THEN** it SHALL keep its icon

### Requirement: Published icon catalog
The system SHALL publish icons in `icons.json` as an object whose `icons` map
holds data URIs by key. Mirrors SHALL reference them through `icon_key`, and the
catalog SHALL declare `icons_url` as `icons.json` when at least one icon is
published.

#### Scenario: Visible mirror with an icon
- **WHEN** a visible mirror with an icon is published
- **THEN** its `icon_key` SHALL exist in the published `icons.json`

#### Scenario: Shared image
- **WHEN** two visible mirrors use the same image
- **THEN** the image SHALL be stored once and both SHALL reference its key

#### Scenario: Unused icon
- **WHEN** no visible mirror references an icon any longer
- **THEN** `icons.json` SHALL no longer contain it after the next write

#### Scenario: Icon catalog over HTTP
- **WHEN** a client requests `/icons.json` next to the public feed, with or
  without credentials
- **THEN** the system SHALL return the published icon catalog with
  `Access-Control-Allow-Origin: *`

### Requirement: Hidden mirrors' icons stay private
Icons used only by hidden mirrors SHALL NOT appear in the published icon catalog
and SHALL be kept locally so they return when the mirror is shown again.

#### Scenario: Hiding and showing a mirror
- **WHEN** a mirror with a unique icon is hidden and later shown again
- **THEN** the icon SHALL be absent from `icons.json` while hidden and present
  again afterwards
