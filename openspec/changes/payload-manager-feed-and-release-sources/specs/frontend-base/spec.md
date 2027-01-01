# Spec Delta

## ADDED Requirements

### Requirement: Set a mirror's icon in the forms
The add form and the edit dialog SHALL both offer two ways to set an icon: upload
an image file, or enter an image URL or `@user`. Only one applies at a time, and
the form SHALL preview the chosen image. The edit dialog SHALL also show the
current icon and allow removing it.

#### Scenario: Choosing a file
- **WHEN** a user chooses an image file
- **THEN** the form shows a preview, and the icon is stored when the form is
  submitted successfully

#### Scenario: Entering a URL
- **WHEN** a user enters an image URL instead of choosing a file
- **THEN** the form shows a preview if the browser can load the image, and the
  icon is stored when the form is submitted successfully

#### Scenario: Switching between upload and URL
- **WHEN** a user has chosen a file and then enters a URL, or the reverse
- **THEN** the later choice replaces the earlier one

#### Scenario: Removing the current icon
- **WHEN** a user removes the icon in the edit dialog and saves
- **THEN** the row no longer shows that icon

#### Scenario: Icon is rejected
- **WHEN** the backend rejects the icon
- **THEN** an error toast shows the reason and the form keeps its values

### Requirement: Show icons in the mirror list
Each mirror row SHALL show the mirror's icon, or a neutral placeholder when it
has none.

#### Scenario: Mirror without an icon
- **WHEN** a mirror has no icon
- **THEN** its row shows the placeholder and keeps the same layout

### Requirement: Show mirrors that need attention
The frontend SHALL show which mirrors need attention and why, for both manual and
scheduled update runs.

#### Scenario: Scheduled run with a problem
- **WHEN** the scheduler status lists a mirror needing attention
- **THEN** the scheduler panel shows its name and the reason

#### Scenario: Manual update with a problem
- **WHEN** a manual update reports that a mirror needs attention
- **THEN** the toast is shown as an error rather than as up to date

### Requirement: Explain that the identifier is permanent
The edit dialog SHALL show the mirror's identifier as read-only, separate from
its editable title.

#### Scenario: Changing the title
- **WHEN** a user changes the title and saves
- **THEN** the row shows the new title and the identifier is unchanged
