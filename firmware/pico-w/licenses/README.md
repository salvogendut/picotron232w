# Binary redistribution notices

Both module builds link the Raspberry Pi Pico SDK, TinyUSB and runtime routines.
The Pico W images additionally link lwIP and the CYW43 driver/resources. Source dependencies and exact revisions are listed
in the firmware README and verified by `build.py`; they are not vendored here.

- `pico-sdk.txt`: Raspberry Pi SDK BSD-3-Clause notice.
- `tinyusb.txt`: TinyUSB MIT notice.
- `lwip.txt`: lwIP BSD-style redistribution notice.
- Include the [PICOTRON BSD 3-Clause notice](../../../LICENSES/BSD-3-Clause.txt) with firmware containing the TCP–RS232 bridge.
- `pico-printf.txt`: printf implementation notice.
- `cyw43-driver-RP.txt`: CYW43 terms for Raspberry Pi semiconductor devices;
  these RP2040 images are distributed for Pico W/WH hardware only.
- `cyw43-driver-alternative.txt`: upstream alternative license, retained for
  provenance; it does not replace the applicable Raspberry Pi-device terms.
- `arm-toolchain-runtime-notices.txt`: unmodified notices distributed with
  Arm GNU 14.3.Rel1, including GCC runtime exceptions and newlib/libgloss notices.
  It also describes tools not linked into these images.

Keep these notices with redistributed binaries. No project-wide license for
the archived hardware/PIC files is introduced or changed by this work.

The new PerryNet backend/integration is GPL-3.0-or-later, with the Pico SDK/CYW43
linking permission in [../LICENSE](../LICENSE). Retain that permission and
`perrynet-GPL-3.0.txt` with the source and binaries. The captured upstream codec
and protocol document retain their upstream GPL terms; neither is linked into
the UF2. [Provenance](../compat/perrynet/provenance.json) records the read-only
compatibility target. The Pico SDK/CYW43 permission does not replace those
components' existing Raspberry Pi-device license conditions.
