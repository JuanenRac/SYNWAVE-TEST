# SYNWAVE's DAB chain beside the community programs

Function by function, with the figures of a run that anyone can repeat. **Everything here is computed on a computer from simulated data: no radio, no transmitter and none of SYNWAVE's hardware.** The community programs are run as separate programs; none of their code is part of SYNWAVE.

`yes`: it does it. `partial`: a part of it. `simulated`: only against a model. `no`: it does not. What a community program offers comes from its own documentation unless a figure here shows it. This page is written by `tools/community/report.py`; do not edit it by hand.

## Multiplexer

Community: ODR-DabMux. SYNWAVE: SYNWAVE-MUX.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| Audio sub-channels, equal (A, B) and unequal protection | yes | yes | 500 of 500 frames carry the same sub-channel bytes as those of ODR-DabMux |
| Output without structural errors (frames, CRCs, FIC) | yes | yes | errors found by the inspector: 0 in synwave-muxd, 0 in ODR-DabMux |
| Output read the same by an independent analyzer (etisnoop) | yes | yes | synwave-muxd: etisnoop and our inspector differ in 0 of 4250 values |
| Processor load | yes | yes | processor seconds per second of multiplex: synwave-muxd under 0.001, ODR-DabMux 0.002 |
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
| ETI to I/Q, read back byte for byte | yes | yes | what synwave-dabmod sends comes back byte for byte through synwave-iq2eti |
| I/Q received by an independent receiver (welle.io) | yes | yes | welle.io lists 4 of 4 services from synwave-dabmod and 4 from ODR-DabMod |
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
| DAB+: AAC LC, HE-AAC, HE-AAC v2 (closeness to the source) | yes | yes | **not met:** SYNWAVE is further from the source than ODR-AudioEnc in 5 of 5 cases (figures below) |
| DAB: MPEG Layer II (closeness to the source) | yes | yes | **not met:** SYNWAVE is further from the source than ODR-AudioEnc in 2 of 2 cases (figures below) |
| ALSA, network and AES67 inputs with clock drift compensation | yes | yes | not measured here |
| JACK, VLC and GStreamer inputs | yes | no | not measured here |
| EDI output | yes | yes | not measured here |
| Listening tests and tries with radio receivers | yes | no | not measured here |

## Programme data

Community: ODR-PadEnc. SYNWAVE: SYNWAVE-ENCODER.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| Services of the encoder chain read by an independent receiver (welle.io) | yes | yes | welle.io reads the service labels: Simulated LC, Simulated MP2, Simulated SBR, Simulated PS |
| Dynamic label read by an independent receiver (welle.io) | yes | yes | welle.io reads the dynamic label of the SYNWAVE encoder |
| DL Plus and MOT slideshow | yes | yes | not measured here |
| Resizing and recompressing pictures | yes | no | not measured here |
| Electronic programme guide (SPI) | partial | no | not measured here |

## Stream analyzer

Community: etisnoop. SYNWAVE: SYNWAVE-TOOLS.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| Reading the FIC: same values | yes | yes | 0 differences with etisnoop in 8915 values |
| Speed | yes | yes | processor time for 12 s of ETI: inspector (Python) 0.16 s, etisnoop (C++) 0.04 s |
| Reading EDI | no | yes | not measured here |
| Checks of the FIC against the frames, JSON report | partial | yes | not measured here |

## Software receiver

Community: dablin, welle.io. SYNWAVE: SYNWAVE-TOOLS.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| DAB and DAB+ sound from ETI and EDI | yes | yes | 4 of 4 services (AAC LC, Layer II, HE-AAC, HE-AAC v2) give the sound of dablin |
| Dynamic label and slideshow | yes | yes | not measured here |
| Graphical player | yes | no | not measured here |
| Live reception from a software defined radio | yes | partial | not measured here |

## Demodulator

Community: dab2eti (dabtools), eti-cmdline (eti-stuff), welle.io. SYNWAVE: SYNWAVE-RF-ANALYZER.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| I/Q to ETI under noise, frequency and clock errors and echoes | yes | yes | 43 cases of simulated noise, offsets, clock error, echoes and protection profiles: synwave-iq2eti misses no byte where it has to decode |
| Tried with real reception | yes | no | not measured here |
| Spectrum mask and modulation error ratio | partial | yes | not measured here |

## Measurements

### Signalling sent by each multiplexer

The same four services from the same files, 500 frames of 24 ms. Read by the SYNWAVE inspector.

| FIG | ODR-DabMux: count | longest gap (frames) | synwave-muxd: count | longest gap (frames) |
|---|---|---|---|---|
| 0/0 | 125 | 4 | 125 | 4 |
| 0/1 | 1503 | 1 | 125 | 4 |
| 0/2 | 1002 | 1 | 125 | 4 |
| 0/8 | 250 | 3 | - | - |
| 0/9 | 251 | 2 | 125 | 4 |
| 0/10 | 126 | 4 | - | - |
| 1/0 | 25 | 20 | 125 | 4 |
| 1/1 | 100 | 8 | 500 | 3 |

### Modulators on the same ETI

Mode I at 2.048 MS/s, I/Q turned to 8 bits without noise. The band beside the block is a coarse figure from the samples, not an emission mask measurement.

| modulator | PAPR 99.99 % dB | 900-1000 kHz against the block dB | processor s per s of signal | synwave-iq2eti: identical frames / written | welle.io: services received |
|---|---|---|---|---|---|
| synwave-dabmod | 9.56 | -87.7 | 0.234 | 485 / 485 | 4 of 4 |
| synwave-dabmod without FIR | 9.56 | -34.5 | 0.127 | 485 / 485 | 4 of 4 |
| ODR-DabMod | 9.56 | -34.5 | 0.038 | 481 / 481 | 4 of 4 |
| ODR-DabMod with its FIR | 9.56 | -89.3 | 0.070 | 473 / 473 | 4 of 4 |

### Audio encoders on the same signals

Generated signals, coded, decoded and measured the same way. Objective figures, not a listening test.

| mode | kbit/s | encoder | spectral distance dB (lower is closer) | left/right error dB | segmental SNR dB |
|---|---|---|---|---|---|
| AAC LC | 128 | SYNWAVE | 0.84 | 0.62 | 18.0 |
| AAC LC | 128 | ODR-AudioEnc | 0.40 | 0.31 | 19.2 |
| AAC LC | 128 | FFmpeg | 0.57 | 0.41 | 16.1 |
| AAC LC | 128 | fdkaac | 0.30 | 0.24 | 20.0 |
| HE-AAC | 64 | SYNWAVE | 1.35 | 0.81 | - |
| HE-AAC | 64 | ODR-AudioEnc | 0.83 | 0.56 | - |
| HE-AAC | 48 | SYNWAVE | 1.70 | 1.03 | - |
| HE-AAC | 48 | ODR-AudioEnc | 1.26 | 0.78 | - |
| HE-AAC v2 | 48 | SYNWAVE | 6.26 | 2.33 | - |
| HE-AAC v2 | 48 | ODR-AudioEnc | 5.39 | 1.69 | - |
| HE-AAC v2 | 32 | SYNWAVE | 6.64 | 2.36 | - |
| HE-AAC v2 | 32 | ODR-AudioEnc | 5.55 | 1.72 | - |
| MP2 | 192 | SYNWAVE | 1.01 | 0.46 | 19.6 |
| MP2 | 192 | ODR-AudioEnc | 0.43 | 0.18 | 12.2 |
| MP2 | 192 | twolame | 0.38 | 0.21 | 22.1 |
| MP2 | 192 | FFmpeg | 0.95 | 0.14 | 15.4 |
| MP2 | 128 | SYNWAVE | 1.91 | 0.93 | 12.6 |
| MP2 | 128 | ODR-AudioEnc | 0.92 | 0.34 | 10.3 |
| MP2 | 128 | twolame | 1.64 | 0.45 | 17.0 |
| MP2 | 128 | FFmpeg | 1.69 | 0.34 | 12.6 |

### Software receiver against dablin

One ensemble with four services; the difference is that between the sound of the two receivers.

| service | dablin s | receiver s | times real time | largest difference (LSB) | rms difference dB |
|---|---|---|---|---|---|
| LC | 11.99 | 0.47 | 25.5 | 0.5 | -86.9 |
| Layer II | 11.98 | 0.89 | 13.4 | 0.5 | -87.0 |
| HE-AAC | 11.98 | 0.51 | 23.4 | 0.5 | -86.9 |
| HE-AAC v2 | 11.98 | 0.48 | 24.7 | 0.6 | -86.5 |

### Demodulators on the same recordings

Frames of sub-channel data without a wrong byte / frames of the recording, of those written, and when the first right one was sent. The other two are made for live use and need seconds to lock, which counts against them here.

| Case | synwave-iq2eti | dab2eti | eti-cmdline |
|---|---|---|---|
| clean | 473/501 of 473, from 0.1 s | 292/501 of 292, from 4.4 s | 343/501 of 360, from 3.1 s |
| snr5 | 220/501 of 473, from 0.2 s | 0/501 of 44 | 48/501 of 348, from 4.1 s |
| snr6 | 458/501 of 473, from 0.1 s | 0/501 of 352 | 300/501 of 348, from 3.5 s |
| snr7 | 473/501 of 473, from 0.1 s | 154/501 of 352, from 3.0 s | 330/501 of 348, from 3.5 s |
| snr8 | 473/501 of 473, from 0.1 s | 277/501 of 352, from 2.9 s | 333/501 of 348, from 3.5 s |
| snr9 | 473/501 of 473, from 0.1 s | 338/501 of 352, from 2.9 s | 335/501 of 348, from 3.1 s |
| snr10 | 473/501 of 473, from 0.1 s | 360/501 of 360, from 2.7 s | 335/501 of 348, from 3.1 s |
| snr12 | 473/501 of 473, from 0.1 s | 360/501 of 360, from 2.7 s | 335/501 of 348, from 3.1 s |
| offset-190kHz | 473/501 of 473, from 0.1 s | nothing | nothing |
| offset-100kHz | 473/501 of 473, from 0.1 s | nothing | nothing |
| offset-35kHz | 473/501 of 473, from 0.1 s | nothing | 251/501 of 264, from 5.1 s |
| offset-5kHz | 473/501 of 473, from 0.1 s | 340/501 of 340, from 3.2 s | 335/501 of 348, from 3.1 s |
| offset+5kHz | 473/501 of 473, from 0.1 s | 380/501 of 380, from 2.3 s | 251/501 of 264, from 5.1 s |
| offset+35kHz | 473/501 of 473, from 0.1 s | nothing | 335/501 of 348, from 3.1 s |
| offset+100kHz | 473/501 of 473, from 0.1 s | nothing | nothing |
| offset+190kHz | 473/501 of 473, from 0.1 s | nothing | nothing |
| clock-100ppm | 469/501 of 469, from 0.1 s | 165/501 of 428, from 1.1 s | 339/501 of 360, from 3.1 s |
| clock-50ppm | 469/501 of 469, from 0.1 s | 428/501 of 428, from 1.1 s | 342/501 of 360, from 3.1 s |
| clock+50ppm | 473/501 of 473, from 0.1 s | 428/501 of 428, from 1.1 s | 342/501 of 360, from 3.1 s |
| clock+100ppm | 473/501 of 473, from 0.1 s | 412/501 of 428, from 1.1 s | 340/501 of 359, from 3.1 s |
| echo_200us_-3dB | 473/501 of 473, from 0.1 s | 412/501 of 428, from 1.1 s | 341/501 of 360, from 3.1 s |
| echo_equal_100us | 473/501 of 473, from 0.1 s | nothing | 154/501 of 360, from 3.6 s |
| carrier_interferer | 473/501 of 473, from 0.1 s | 428/501 of 428, from 1.1 s | 342/501 of 360, from 3.1 s |
| full_multiplex | 481/501 of 481, from 0.0 s | 400/501 of 400, from 1.8 s | 344/501 of 356, from 3.0 s |
| eep0 | 473/501 of 473, from 0.2 s | 0/501 of 428 | 335/501 of 359, from 3.5 s |
| eep1 | 473/501 of 473, from 0.2 s | 428/501 of 428, from 1.1 s | nothing |
| eep2 | 477/501 of 477, from 0.1 s | 432/501 of 432, from 1.1 s | nothing |
| uep0 | 481/501 of 481, from 0.0 s | 436/501 of 436, from 1.0 s | 343/501 of 360, from 3.4 s |
| uep1 | 477/501 of 477, from 0.1 s | 432/501 of 432, from 1.1 s | 0/501 of 399 |
| uep2 | 477/501 of 477, from 0.1 s | 432/501 of 432, from 1.1 s | 339/501 of 359, from 3.5 s |
| uep3 | 477/501 of 477, from 0.0 s | 432/501 of 432, from 1.0 s | 339/501 of 359, from 3.4 s |
| uep4 | 477/501 of 477, from 0.1 s | 432/501 of 432, from 1.1 s | 379/501 of 399, from 2.5 s |
| uep5 | 473/501 of 473, from 0.1 s | 428/501 of 428, from 1.1 s | 375/501 of 399, from 2.5 s |
| uep6 | 473/501 of 473, from 0.1 s | 428/501 of 428, from 1.1 s | 342/501 of 359, from 3.1 s |
| uep7 | 477/501 of 477, from 0.1 s | 432/501 of 432, from 1.1 s | 339/501 of 359, from 3.5 s |
| uep8 | 477/501 of 477, from 0.1 s | 432/501 of 432, from 1.0 s | nothing |
| uep9 | 481/501 of 481, from 0.0 s | 436/501 of 436, from 1.0 s | nothing |
| mode2_clean | 483/501 of 483, from 0.0 s | mode I only | mode I only |
| mode3_clean | 484/500 of 484, from 0.0 s | mode I only | mode I only |
| mode4_clean | 477/501 of 477, from 0.1 s | mode I only | mode I only |
| mode2_noisy | 483/501 of 483, from 0.0 s | mode I only | mode I only |
| mode3_noisy | 484/500 of 484, from 0.0 s | mode I only | mode I only |
| mode4_noisy | 477/501 of 477, from 0.1 s | mode I only | mode I only |

### Processor time of the demodulators

All cases of the table above.

| Demodulator | Processor seconds for each second of signal |
|---|---|
| synwave-iq2eti | 0.062 |
| dab2eti | 0.183 |
| eti-cmdline | 0.684 |

## Versions of the run

- SYNWAVE-ENCODER `495f4d1b3669`
- SYNWAVE-MUX `23c87396d683`
- SYNWAVE-RF `03a0349744ba`
- SYNWAVE-RF-ANALYZER `539a95a2a57e`
- SYNWAVE-TOOLS `8f29f003b844`
- dablin 1.15.0-1build3
- fdkaac 1.0.0-1build1
- ffmpeg 7:6.1.1-3ubuntu5
- libfaad2 2.11.1-1build1
- odr-dabmod 2.6.0+ds-1build2
- odr-dabmux 4.4.1+ds-1build2
- odr-padenc 3.0.0-2build3
- twolame 0.4.0-2build3
- welle.io 2.4+ds-2build5
- etisnoop 8a5763bbc35cce7de698cfeac13ef3e2d9f63ae2
- ODR-AudioEnc 20d3b59de3aa330059139d54a40c368230683a7b

## Repeating it

On Ubuntu 24.04 that may be thrown away (a container or a virtual machine), since it installs system packages:

```sh
bash tools/community/setup.sh build/community/tools
python3 tools/community/measure.py --work build/community --out docs/community/results.json
python3 tools/community/report.py
```

`--only mux,analyzer` runs some sections. The commits of the SYNWAVE repositories are those of `tools/community/pins.json`; the community programs built from source are at the commits written in `setup.sh`, the rest are the packages of the distribution. The workflow `Community comparison` runs the same three steps on a pull request that changes `tools/community/`.
