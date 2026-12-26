# r4sputin

r4sputin is a private backup orchestrator. It receives backup files
(database exports and file archives) sent by the WordPress websites of
its operator's clients, and stores them in Google Drive, in a folder
chosen for each website.

It is not a public service. Websites are registered by the operator and
can only send backups with their own API key.

How it uses Google: the app requests the drive.file scope, which gives
access only to files the app creates and files a user explicitly opens
with it. It does not browse the rest of the Google Drive.

Privacy policy: [privacy](privacy)

Contact: database035@gmail.com
