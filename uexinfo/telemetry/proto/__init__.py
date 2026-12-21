"""Schéma de la télémétrie de Star Citizen (`sc.game.telemetry.v1`), tiré du SDK officiel.

Source : SDK Star Citizen sc-5.0.4 de Cloud Imperium Games
(https://github.com/cig-oss/starcitizen-sdk/releases/tag/sc-5.0.4, archive
`starcitizen-sdk-sc-5.0.4.zip`, SHA-256 691f7e2c90d028431185fb01b2addba3d6f8c2f1b532f5392441d4b4dbefdfbc).

- `api.proto`, `types.proto` : copies sans changement de `crates/sc-telemetry-proto/proto/sc/game/telemetry/v1/`.
- `api_pb2.py`, `types_pb2.py` : générés par `grpc_tools.protoc` (grpcio-tools 1.81.2, protobuf 6.33) :
      python -m grpc_tools.protoc -I <proto> --python_out=<sortie> sc/game/telemetry/v1/types.proto sc/game/telemetry/v1/api.proto
  Seul changement à la main : dans `api_pb2.py`, l'import `from sc.game.telemetry.v1 import types_pb2`
  devient `from . import types_pb2` (paquet local).
- `LICENSE.txt` : Star Citizen Developer Terms and Licence (usage gratuit et non commercial, pour Star Citizen
  seulement). uexinfo est un projet indépendant, ni approuvé ni soutenu par RSI ou Cloud Imperium Games.
"""
