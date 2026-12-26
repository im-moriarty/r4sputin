# Privacy Policy

Last updated: 2026-12-26

This policy explains how r4sputin, operated by Douglas Araújo, accesses,
uses, stores and shares data, including data obtained through Google APIs.

## Data the app receives

- Backup files sent by registered WordPress websites: database exports
  and archives of website files. These files may contain personal data
  that the website itself holds, such as user accounts, email addresses
  or form submissions.
- A record for each backup: website name, file name, file size, date and
  time, upload status, and the file ID in Google Drive.
- For each website: an API key used to authenticate its uploads, and the
  ID of its Google Drive folder.
- A Google OAuth refresh token, which lets the app upload to Google Drive.
  It is stored in a token file on the server.

## How the app uses Google user data

The app uses the scope https://www.googleapis.com/auth/drive.file. It
uploads each backup into the Google Drive folder assigned to the website
and keeps the file ID to track the backup. It does not read, list or
change other files in the Google Drive account.

The use of information received from Google APIs will conform with
Google's Limited Use requirements.

## Storage and retention

- The server keeps a temporary copy of each backup while it uploads. After
  a successful upload, that copy is deleted from the server.
- If an upload fails, the copy stays on the server so the backup is not
  lost. It is not deleted automatically.
- Backups in Google Drive are kept until they are deleted. The app does
  not yet apply an automatic retention rule.

## Sharing

We do not sell data, use it for advertising, or share it with third
parties. Backups are sent only to Google Drive, where they are stored.

## Human access

People do not read backup contents, except to restore a website for its
owner, to investigate a security incident, or to comply with law.

## Revoking access and deletion

- You can revoke the app's access at https://myaccount.google.com/permissions.
- To request deletion of backups or of a website's record, contact
  database035@gmail.com.

## Changes

We update this page when the app changes. The date at the top shows the
last update.

## Contact

database035@gmail.com
