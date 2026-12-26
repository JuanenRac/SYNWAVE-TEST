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
| Transmission modes II, III and IV | yes | yes | not measured here |
| Labels, programme type, language, date and time, announcements | yes | yes | not measured here |
| Service linking, frequency information, other ensembles, FIG 2 labels | yes | yes | not measured here |
| Packet mode: signalling | yes | yes | not measured here |
| Packet mode: making the packets | yes | yes | not measured here |
| ETI and EDI outputs, EDI with PFT and FEC, time stamps | yes | yes | not measured here |
| Inputs from EDI, ZeroMQ and files | yes | yes | not measured here |
| Changing the services without restarting the multiplex | partial | partial | not measured here |
| Remote control while running | yes | yes | not measured here |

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
| DAB+ (AAC LC, HE-AAC, HE-AAC v2) and DAB (MPEG Layer II) coding | yes | yes | not measured here |
| ALSA, network and AES67 inputs with clock drift compensation | yes | yes | not measured here |
| JACK, VLC and GStreamer inputs | yes | yes | not measured here |
| EDI output | yes | yes | not measured here |
| Listening tests and tries with radio receivers | yes | no | not measured here |

## Programme data

Community: ODR-PadEnc. SYNWAVE: SYNWAVE-ENCODER.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| Services of the encoder chain read by an independent receiver (welle.io) | yes | yes | welle.io reads the service labels: Simulated LC, Simulated MP2, Simulated SBR, Simulated PS |
| Dynamic label read by an independent receiver (welle.io) | yes | yes | welle.io reads the dynamic label of the SYNWAVE encoder |
| DL Plus and MOT slideshow | yes | yes | not measured here |
| Resizing and recompressing pictures | yes | yes | not measured here |
| Electronic programme guide (SPI) | partial | no | not measured here |

## Stream analyzer

Community: etisnoop. SYNWAVE: SYNWAVE-TOOLS.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| Reading the FIC: same values | yes | yes | 0 differences with etisnoop in 8915 values |
| Speed | yes | yes | processor time for 12 s of ETI: inspector (Python) 0.06 s, etisnoop (C++) 0.05 s |
| Reading EDI | no | yes | not measured here |
| Checks of the FIC against the frames, JSON report | partial | yes | not measured here |

## Software receiver

Community: dablin, welle.io. SYNWAVE: SYNWAVE-TOOLS.

| Function | Community | SYNWAVE | Measured |
|---|---|---|---|
| DAB and DAB+ sound from ETI and EDI | yes | yes | 4 of 4 services (AAC LC, Layer II, HE-AAC, HE-AAC v2) give the sound of dablin |
| Dynamic label and slideshow | yes | yes | not measured here |
| Graphical player | yes | yes | not measured here |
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
| synwave-dabmod | 9.56 | -87.7 | 0.023 | 485 / 485 | 4 of 4 |
| synwave-dabmod without FIR | 9.56 | -34.5 | 0.013 | 485 / 485 | 4 of 4 |
| ODR-DabMod | 9.56 | -34.5 | 0.039 | 481 / 481 | 4 of 4 |
| ODR-DabMod with its FIR | 9.56 | -89.3 | 0.075 | 473 / 473 | 4 of 4 |

### Software receiver against dablin

One ensemble with four services; the difference is that between the sound of the two receivers.

| service | dablin s | receiver s | times real time | largest difference (LSB) | rms difference dB |
|---|---|---|---|---|---|
| LC | 12.00 | 0.27 | 44.0 | 0.5 | -86.9 |
| Layer II | 11.98 | 0.49 | 24.6 | 0.5 | -87.0 |
| HE-AAC | 11.98 | 0.34 | 34.7 | 0.5 | -86.9 |
| HE-AAC v2 | 11.98 | 0.33 | 35.7 | 0.6 | -86.5 |

### Demodulators on the same recordings

Frames of sub-channel data without a wrong byte / frames of the recording, of those written, and when the first right one was sent. The other two are made for live use and need seconds to lock, which counts against them here.

| Case | synwave-iq2eti | dab2eti | eti-cmdline |
|---|---|---|---|
| clean | 481/501 of 481, from 0.0 s | 428/501 of 428, from 1.2 s | 349/501 of 360, from 3.0 s |
| snr5 | 226/501 of 481, from 0.0 s | 0/501 of 80 | 58/501 of 356, from 3.4 s |
| snr6 | 465/501 of 481, from 0.0 s | 4/501 of 404, from 4.5 s | 306/501 of 356, from 3.4 s |
| snr7 | 481/501 of 481, from 0.0 s | 0/501 of 72 | 339/501 of 356, from 3.4 s |
| snr8 | 481/501 of 481, from 0.0 s | 332/501 of 364, from 2.7 s | 341/501 of 356, from 3.0 s |
| snr9 | 481/501 of 481, from 0.0 s | 260/501 of 364, from 2.7 s | 343/501 of 356, from 3.0 s |
| snr10 | 481/501 of 481, from 0.0 s | 363/501 of 364, from 2.7 s | 343/501 of 356, from 3.0 s |
| snr12 | 481/501 of 481, from 0.0 s | nothing | 343/501 of 356, from 3.0 s |
| offset-190kHz | 481/501 of 481, from 0.0 s | nothing | nothing |
| offset-100kHz | 481/501 of 481, from 0.0 s | nothing | nothing |
| offset-35kHz | 481/501 of 481, from 0.0 s | nothing | 175/501 of 188, from 7.0 s |
| offset-5kHz | 481/501 of 481, from 0.0 s | 300/501 of 300, from 4.2 s | 259/501 of 272, from 5.0 s |
| offset+5kHz | 481/501 of 481, from 0.0 s | 344/501 of 344, from 3.2 s | 343/501 of 356, from 3.0 s |
| offset+35kHz | 481/501 of 481, from 0.0 s | nothing | 344/501 of 356, from 3.0 s |
| offset+100kHz | 481/501 of 481, from 0.0 s | nothing | nothing |
| offset+190kHz | 481/501 of 481, from 0.0 s | nothing | nothing |
| clock-100ppm | 477/501 of 477, from 0.0 s | 147/501 of 436, from 1.0 s | 346/501 of 360, from 3.0 s |
| clock-50ppm | 477/501 of 477, from 0.0 s | 436/501 of 436, from 1.0 s | 347/501 of 360, from 3.0 s |
| clock+50ppm | 481/501 of 481, from 0.0 s | 436/501 of 436, from 1.0 s | 347/501 of 360, from 3.0 s |
| clock+100ppm | 481/501 of 481, from 0.0 s | 421/501 of 436, from 1.0 s | 345/501 of 359, from 3.0 s |
| echo_200us_-3dB | 481/501 of 481, from 0.0 s | 422/501 of 436, from 1.0 s | 344/501 of 360, from 3.0 s |
| echo_equal_100us | 481/501 of 481, from 0.0 s | nothing | 148/501 of 360, from 3.4 s |
| carrier_interferer | 481/501 of 481, from 0.0 s | 436/501 of 436, from 1.0 s | 347/501 of 360, from 3.0 s |
| full_multiplex | 477/501 of 477, from 0.1 s | 364/501 of 364, from 2.7 s | 341/501 of 352, from 3.0 s |
| eep0 | 477/501 of 477, from 0.1 s | 0/501 of 432 | 339/501 of 360, from 3.5 s |
| eep1 | 473/501 of 473, from 0.1 s | 428/501 of 428, from 1.1 s | nothing |
| eep2 | 481/501 of 481, from 0.0 s | 436/501 of 436, from 1.0 s | nothing |
| uep0 | 477/501 of 477, from 0.1 s | 432/501 of 432, from 1.1 s | 339/501 of 359, from 3.5 s |
| uep1 | 477/501 of 477, from 0.1 s | 432/501 of 432, from 1.1 s | 0/501 of 399 |
| uep2 | 473/501 of 473, from 0.2 s | 428/501 of 428, from 1.1 s | 375/501 of 399, from 2.6 s |
| uep3 | 473/501 of 473, from 0.2 s | 428/501 of 428, from 1.1 s | 375/501 of 400, from 2.6 s |
| uep4 | 477/501 of 477, from 0.0 s | 432/501 of 432, from 1.0 s | 379/501 of 399, from 2.4 s |
| uep5 | 477/501 of 477, from 0.0 s | 432/501 of 432, from 1.0 s | 379/501 of 400, from 2.4 s |
| uep6 | 477/501 of 477, from 0.1 s | 432/501 of 432, from 1.0 s | 346/501 of 359, from 3.0 s |
| uep7 | 477/501 of 477, from 0.0 s | 432/501 of 432, from 1.0 s | 339/501 of 360, from 3.4 s |
| uep8 | 477/501 of 477, from 0.1 s | 432/501 of 432, from 1.1 s | nothing |
| uep9 | 473/501 of 473, from 0.1 s | 428/501 of 428, from 1.1 s | nothing |
| mode2_clean | 485/501 of 485, from 0.0 s | mode I only | mode I only |
| mode3_clean | 484/500 of 484, from 0.0 s | mode I only | mode I only |
| mode4_clean | 483/501 of 483, from 0.0 s | mode I only | mode I only |
| mode2_noisy | 485/501 of 485, from 0.0 s | mode I only | mode I only |
| mode3_noisy | 484/500 of 484, from 0.0 s | mode I only | mode I only |
| mode4_noisy | 483/501 of 483, from 0.0 s | mode I only | mode I only |

### Processor time of the demodulators

All cases of the table above.

| Demodulator | Processor seconds for each second of signal |
|---|---|
| synwave-iq2eti | 0.062 |
| dab2eti | 0.182 |
| eti-cmdline | 0.690 |

## Versions of the run

- SYNWAVE-ENCODER `34b994ddfa80`
- SYNWAVE-MUX `4520a98b78fb`
- SYNWAVE-RF `c44d62e06002`
- SYNWAVE-RF-ANALYZER `44746c9a3b9e`
- SYNWAVE-TOOLS `75f47f06fae9`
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
