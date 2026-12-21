"""Télémétrie du jeu (Star Citizen 5.0+), en lecture seule.

Le jeu sert un flux gRPC local (127.0.0.1:2942, ~20 trames/s) quand « Game Telemetry » est
activée dans ses options (Comms, FOIP, VR & Head Tracking). Chaque appel présente la phrase
secrète que le jeu range dans `user/client/0/Profiles/default/attributes.xml`
(`GameTelemetryPassphrase`) : uexinfo la relit là, ne l'affiche jamais et ne la copie nulle part.

- `snapshot.py` : trame → dictionnaire simple (lieu, oxygène, air respirable, solde, contrat suivi,
  saut quantique, événements). Pur, testé.
- `client.py` : fil d'arrière-plan qui suit le flux, se reconnecte, garde la dernière trame.
- `proto/` : schéma officiel du SDK de CIG et code généré.

uexinfo n'appelle que `TelemetryStream` : jamais `TriggerGameAction` (aucune action envoyée au jeu).
"""
