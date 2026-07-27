# Photos — CrossFit Hygie

Galerie photos privée du box, protégée par un code d'accès. Site statique
hébergé sur GitHub Pages : les photos sont **chiffrées** (AES-256-GCM) avant
d'être poussées dans le repo — sans le code, elles sont illisibles, même en
parcourant le repo GitHub. Le déchiffrement se fait dans le navigateur.

## Ajouter un album

```bash
cd ~/Cowork/Perso/photos
python3 admin.py add "WOD Parent-Enfant" ~/Desktop/photos-wod --date 2026-07-27
git add -A && git commit -m "Album WOD Parent-Enfant" && git push
```

Le script demande le code d'accès, redimensionne les photos (1600 px max +
vignettes) et les chiffre. Les originaux ne sont pas modifiés.

## Autres commandes

```bash
python3 admin.py list           # lister les albums
python3 admin.py remove <slug>  # supprimer un album
python3 admin.py change-code    # changer le code (rechiffre tout)
```

## Notes

- Le code d'accès n'est stocké nulle part : il sert à dériver la clé de
  chiffrement (PBKDF2, 200 000 itérations). Si tu le perds et que tu n'as
  plus les originaux, les photos sont irrécupérables.
- Un seul code pour tout le site. Le changer = `change-code` + `git push`.
- Limite GitHub : rester sous ~1 Go au total (≈ 2 000 photos redimensionnées).
- La page envoie `noindex` : pas d'indexation par les moteurs de recherche.
