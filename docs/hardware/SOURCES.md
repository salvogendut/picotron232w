# Revision D primary design references

Reviewed 2026-11-04. These sources establish component limits and pin functions;
the circuit decisions below are engineering inferences, not measured results.

| Reference | Applied to D |
| --- | --- |
| [Raspberry Pi Pico W datasheet](https://datasheets.raspberrypi.com/picow/pico-w-datasheet.pdf), §§2.1, 2.2.1, 3.4–3.5 | Physical pin 36 is regulated 3.3 V out; external load recommendation below 300 mA, capacity dependent on VSYS/module load. Pin 39 VSYS; onboard USB diode and external-source Schottky OR-ing. 14 × 9 mm antenna clearance at board edge. RP2040 W/WH, not Pico 2 W |
| [RP2040 datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf), ch. 3 and §5.5.3 | GPIO is not 5 V tolerant. PIO resources, input synchronization, reset pull resistance and GPIO limits |
| [TI SN74LVC244A](https://www.ti.com/lit/ds/symlink/sn74lvc244a.pdf), §§5.3–5.6, 7.1–7.4 | DIP20 channel/OE pin pairs; 5.5 V input and disabled-output operation; Ioff when unpowered. U3 bank 2 grounds all inputs and switches output enable to obtain low or high impedance. At 3.3 V ±0.3 V, −40..85°C: OE enable max 7.6 ns, disable max 6.5 ns under the specified test load; not a board timing guarantee |
| [TI SN74LVC245A](https://www.ti.com/lit/ds/symlink/sn74lvc245a.pdf) | DIP20 3.3 V bidirectional data translator, DIR/OE polarity, 5 V host-input tolerance and Ioff; 3.3 V outputs target the CPC TTL bus |
| [Bourns 4100R](https://www.bourns.com/data/global/pdfs/4100R.pdf), pp. 1–2 | 4116R-1-330LF = DIP16, eight isolated 33 Ω elements, ±1 Ω; opposite pin pairs 1–16 through 8–9. 0.25 W/element at 70°C. Circuit 2/bussed is unsuitable |
| [ADI MAX3222–MAX3241](https://www.analog.com/media/en/technical-documentation/data-sheets/max3222-max3241.pdf) | MAX3232EPE+ DIP16, 3.3 V operation, four charge-pump capacitors, bipolar RS232. E is temperature grade in this ordering code. 220 nF X7R retained from C |
| [Same Sky PJ-002A](https://www.sameskydevices.com/product/resource/pj-002a.pdf), 2025-03-11, p. 2; [older CUI drawing](https://people.ece.cornell.edu/land/courses/ece4760/FinalProjects/s2012/mh648_dpm97/mh648_dpm97/data_sheets/PJ-002A.pdf) | Updated 2026-11-26 for the owner's connector: pin 1 slot 3.5 × 1 mm, pins 2/3 slots 3 × 1 mm, 6 mm main-pin spacing and 4.7 mm side offset. Pad 1 positive centre, 2 grounded sleeve, 3 sleeve-switch unused; board input regulated 5 V only. Replaces the PJ-102AH round-hole footprint in D |
| [Vishay 1N5817–1N5819](https://www.vishay.com/docs/88525/1n5817.pdf) | D1/D2 axial Schottky source isolation; 1 A rating is not proof of available host current |
| [Panasonic FR series](https://industrial.panasonic.com/cdbs/www-data/pdf/RDF0000/ast-ind-152839.pdf) | EEUFR1A101 bulk capacitors, 100 µF/10 V, 5 × 11 mm, 2 mm lead pitch |

The [official CYW43 driver](https://github.com/raspberrypi/pico-sdk/blob/master/src/rp2_common/pico_cyw43_driver/cyw43_bus_pio_spi.c)
claims a PIO state machine/program and two DMA channels. The
[Pico W board definitions](https://github.com/raspberrypi/pico-sdk/blob/master/src/boards/include/boards/pico_w.h)
identify the internal radio GPIOs. Firmware must allocate bus/radio resources
explicitly; sufficient GPIO alone does not prove a viable implementation.

Connector numbering, EDAC/IDC/DB9 mechanics and original USIFAC attribution use
the preserved [Revision A sources](https://github.com/salvogendut/enhanced-rs232-4-CPC/blob/c21f7037ae9cb7919a285f4bd32d643b82306b59/docs/SOURCES.md) and
[Revision C sources](https://github.com/salvogendut/enhanced-rs232-4-CPC/blob/c21f7037ae9cb7919a285f4bd32d643b82306b59/docs/pico-rev-C-tht/SOURCES.md). No earlier board is overwritten.
The independent D checker reads the actual exported KiCad netlist and PCB.
