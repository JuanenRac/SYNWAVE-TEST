# SYNWAVE's DAB chain beside the community programs

Function by function, with the figures of a run that anyone can repeat. **Everything here is computed on a computer from simulated data: no radio, no transmitter and none of SYNWAVE's hardware.** The community programs are run as separate programs; none of their code is part of SYNWAVE.

`yes`: it does it. `partial`: a part of it. `simulated`: only against a model. `no`: it does not. What a community program offers comes from its own documentation unless a figure here shows it. This page is written by `tools/community/report.py`; do not edit it by hand.

## Multiplexer

Community: ODR-DabMux. SYNWAVE: SYNWAVE-MUX.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| Audio sub-channels, equal (A, B) and unequal protection | yes | yes | not measured here |
| Output without structural errors (frames, CRCs, FIC) | yes | yes | not measured here |
| Output read the same by an independent analyzer (etisnoop) | yes | yes | not measured here |
| Processor load | yes | yes | not measured here |
| Transmission mode I | yes | yes | not measured here |
| Transmission modes II, III and IV | yes | no | not measured here |
| Labels, programme type, language, date and time, announcements | yes | yes | not measured here |
| Service linking, frequency information, other ensembles, FIG 2 labels | yes | yes | not measured here |
| Packet mode: signalling | yes | yes | not measured here |
| Packet mode: making the packets | yes | no | not measured here |
| ETI and EDI outputs, EDI with PFT and FEC, time stamps | yes | yes | not measured here |
| Inputs from EDI, ZeroMQ and files | yes | yes | not measured here |
| Changing the services without restarting the multiplex | partial | partial | not measured here |
| Remote control while running | yes | partial | not measured here |

## Modulator

Community: ODR-DabMod. SYNWAVE: SYNWAVE-RF (in software), SYNWAVE-FPGA (design).

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| ETI to I/Q, read back byte for byte | yes | yes | not measured here |
| I/Q received by an independent receiver (welle.io) | yes | yes | not measured here |
| Transmission modes I to IV | yes | yes | not measured here |
| FIR filter, crest factor reduction | yes | yes | not measured here |
| Predistortion | partial | simulated | not measured here |
| Transmitter identification (TII) | yes | partial | not measured here |
| Single frequency network timing from TIST | yes | simulated | not measured here |
| Direct output to software defined radios | yes | no | not measured here |
| Tried on the air | yes | no | not measured here |

## Audio encoder

Community: ODR-AudioEnc, twolame. SYNWAVE: SYNWAVE-ENCODER.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| DAB+: AAC LC, HE-AAC, HE-AAC v2 (closeness to the source) | yes | yes | not measured here |
| DAB: MPEG Layer II (closeness to the source) | yes | yes | not measured here |
| ALSA, network and AES67 inputs with clock drift compensation | yes | yes | not measured here |
| JACK, VLC and GStreamer inputs | yes | no | not measured here |
| EDI output | yes | yes | not measured here |
| Listening tests and tries with radio receivers | yes | no | not measured here |

## Programme data

Community: ODR-PadEnc. SYNWAVE: SYNWAVE-ENCODER.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| Services of the encoder chain read by an independent receiver (welle.io) | yes | yes | not measured here |
| Dynamic label read by an independent receiver (welle.io) | yes | yes | not measured here |
| DL Plus and MOT slideshow | yes | yes | not measured here |
| Resizing and recompressing pictures | yes | no | not measured here |
| Electronic programme guide (SPI) | partial | no | not measured here |

## Stream analyzer

Community: etisnoop. SYNWAVE: SYNWAVE-TOOLS.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| Reading the FIC: same values | yes | yes | not measured here |
| Speed | yes | yes | not measured here |
| Reading EDI | no | yes | not measured here |
| Checks of the FIC against the frames, JSON report | partial | yes | not measured here |

## Software receiver

Community: dablin, welle.io. SYNWAVE: SYNWAVE-TOOLS.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| DAB and DAB+ sound from ETI and EDI | yes | yes | not measured here |
| Dynamic label and slideshow | yes | yes | not measured here |
| Graphical player | yes | no | not measured here |
| Live reception from a software defined radio | yes | partial | not measured here |

## Demodulator

Community: dab2eti (dabtools), eti-cmdline (eti-stuff), welle.io. SYNWAVE: SYNWAVE-RF-ANALYZER.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| I/Q to ETI under noise, frequency and clock errors and echoes | yes | yes | not measured here |
| Tried with real reception | yes | no | not measured here |
| Spectrum mask and modulation error ratio | partial | yes | not measured here |

## Measurements

No run has been recorded yet.

## Versions of the run

No run has been recorded yet.

## Repeating it

On Ubuntu 24.04 that may be thrown away (a container or a virtual machine), since it installs system packages:

```sh
bash tools/community/setup.sh build/community/tools
python3 tools/community/measure.py --work build/community --out docs/community/results.json
python3 tools/community/report.py
```

`--only mux,analyzer` runs some sections. The commits of the SYNWAVE repositories are those of `tools/community/pins.json`; the community programs built from source are at the commits written in `setup.sh`, the rest are the packages of the distribution. The workflow `Community comparison` runs the same three steps on a pull request that changes `tools/community/`.
