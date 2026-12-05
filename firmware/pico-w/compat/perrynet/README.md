# PerryNet v1 compatibility target

Read-only snapshot from the owner's sibling `../PerryNet`, 2026-11-29, base
commit `34621682887c3cc08b527f756176d5fbb5d18346` with pre-existing local changes.
`provenance.json` records SHA256 hashes of the source/specification read.
`reference.py` is the unchanged upstream `tools/perrynet.py`, used as the wire
oracle and by the USB helper. `protocol-v1.md` is the captured protocol document.
Both retain upstream **GPL-3.0-or-later**; the full text is in
`../../licenses/perrynet-GPL-3.0.txt`. No file in the sibling checkout was changed.

The Pico raw-lwIP backend is a new implementation of the protocol behavior;
it does not contain the ESP8266 Arduino runtime or ESP8266 binary. Differences,
resource limits and validation scope are documented in [PERRYNET.md](../../PERRYNET.md).
