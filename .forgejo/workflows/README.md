Dieser Ordner hält auf git.darc.de die Abläufe an: Forgejo führt sonst die aus
`.github/workflows` aus. Solange es ihn gibt und keine `.yml` darin liegt, läuft
dort nichts. Gebaut wird auf GitLab (`.gitlab-ci.yml`), git.darc.de bekommt nur
Kopien. Nicht löschen.
