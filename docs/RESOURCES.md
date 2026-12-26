# Processor and memory beside the community programs

Each piece of SYNWAVE's DAB chain and the community program that does the same work, on the same input and the same machine. **Simulated data in files on a shared runner of GitHub: no radio and none of SYNWAVE's hardware; neither a CM5 nor a CM7S has been measured.** What each program can do is in [COMMUNITY.md](COMMUNITY.md). This page is written by `tools/resources/resource_report.py`; do not edit it by hand.

- **CPU s per s of signal**: processor time (user and system, all cores) divided by the length of the signal; 0.01 is one hundredth of a core in real time. Median of the runs.
- **Most cores at once**: the busiest half second. A program that goes as fast as it can shows about 1 per thread that works.
- **Memory held**: resident memory of all its processes, median over the second half of the run. **Memory peak**: the most it held.
- Memory includes the shared libraries each program loads.

## Behind in processor time, by what fixing it gains

`Instances`: how many a computer runs for four multiplexes of 32 services; the gain is the difference times that. Differences under 5 % are left out.

| Processor | Piece | Function | Against | SYNWAVE | Community | Ratio | Instances | Cores saved |
|---|---|---|---|---|---|---|---|---|
| x86-64 | Audio encoder | DAB+ AAC LC 128 kbit/s | ODR-AudioEnc | 0.0155 | 0.0132 | 1.18x | 128 | 0.299 |
| ARM64 | Audio encoder | DAB+ AAC LC 128 kbit/s | ODR-AudioEnc | 0.0122 | 0.0098 | 1.24x | 128 | 0.299 |
| ARM64 | Programme data | AAC LC 128 kbit/s with dynamic label and slideshow | ODR-AudioEnc + ODR-PadEnc | 0.0122 | 0.0115 | 1.06x | 128 | 0.0853 |

## Behind in memory, by what fixing it gains

| Processor | Piece | Function | Against | SYNWAVE | Community | Ratio | Instances | MB saved |
|---|---|---|---|---|---|---|---|---|
| x86-64 | Stream analyzer | Read five minutes of ETI with 32 services | etisnoop | 12.6 | 4.9 | 2.58x | 1 | 7.7 |
| ARM64 | Stream analyzer | Read five minutes of ETI with 32 services | etisnoop | 11.7 | 4.2 | 2.77x | 1 | 7.5 |

## Figures on ARM64

Neoverse-N2, 4 logical processors.

| Piece | Function | Program | CPU s per s of signal | Most cores at once | Memory held MB | Memory peak MB | SYNWAVE / this: CPU | SYNWAVE / this: memory |
|---|---|---|---|---|---|---|---|---|
| Multiplexer | ETI of a multiplex, 4 services | synwave-muxd | 0.00018 | 0.98 | 4.4 | 4.4 | - | - |
|  |  | ODR-DabMux | 0.00065 | 1.03 | 11.4 | 12.6 | 0.28x | 0.38x |
| Multiplexer | ETI of a multiplex, 32 services | synwave-muxd | 0.00055 | 1.02 | 5.2 | 5.2 | - | - |
|  |  | ODR-DabMux | 0.0017 | 1.05 | 11.8 | 13.0 | 0.32x | 0.44x |
| Modulator | ETI to I/Q at 2.048 MS/s, without FIR filter | synwave-dabmod | 0.0088 | 1.00 | 6.5 | 6.5 | - | - |
|  |  | ODR-DabMod | 0.0910 | 1.38 | 15.4 | 28.3 | 0.10x | 0.42x |
| Modulator | ETI to I/Q at 2.048 MS/s, with FIR filter | synwave-dabmod | 0.0350 | 1.02 | 9.5 | 11.0 | - | - |
|  |  | ODR-DabMod | 0.151 | 1.43 | 37.0 | 37.0 | 0.23x | 0.26x |
| Audio encoder | DAB+ AAC LC 128 kbit/s | synwave-encoderd | 0.0122 | 1.00 | 8.1 | 8.2 | - | - |
|  |  | ODR-AudioEnc | 0.0098 | 0.04 | 11.0 | 12.7 | 1.24x | 0.73x |
| Audio encoder | DAB+ HE-AAC 64 kbit/s | synwave-encoderd | 0.0090 | 1.00 | 7.3 | 7.5 | - | - |
|  |  | ODR-AudioEnc | 0.0120 | 0.08 | 11.1 | 12.8 | 0.75x | 0.66x |
| Audio encoder | DAB+ HE-AAC v2 32 kbit/s | synwave-encoderd | 0.0075 | 0.98 | 8.6 | 8.7 | - | - |
|  |  | ODR-AudioEnc | 0.0082 | 0.06 | 11.1 | 12.7 | 0.92x | 0.78x |
| Audio encoder | DAB Layer II 128 kbit/s | synwave-encoderd | 0.0070 | 0.98 | 6.3 | 6.3 | - | - |
|  |  | ODR-AudioEnc | 0.0067 | 0.04 | 10.2 | 11.9 | 1.05x | 0.62x |
| Programme data | AAC LC 128 kbit/s with dynamic label and slideshow | synwave-encoderd with PAD | 0.0122 | 0.99 | 8.1 | 8.2 | - | - |
|  |  | ODR-AudioEnc + ODR-PadEnc | 0.0115 | 0.06 | 24.0 | 24.0 | 1.06x | 0.34x |
| Stream analyzer | Read five minutes of ETI with 32 services | synwave inspector (Python) | 0.0031 | 0.99 | 11.7 | 12.0 | - | - |
|  |  | etisnoop | 0.0101 | 1.02 | 4.2 | 4.3 | 0.30x | 2.77x |
| Software receiver | Sound of one LC service from ETI | synwave-rx | 0.0035 | 0.95 | 2.3 | 2.3 | - | - |
|  |  | dablin | 0.0052 | 0.04 | 7.4 | 8.6 | 0.68x | 0.32x |
| Software receiver | Sound of one Layer II service from ETI | synwave-rx | 0.00067 | 0.80 | 2.0 | 2.0 | - | - |
|  |  | dablin | 0.0025 | 0.04 | 7.4 | 8.8 | 0.27x | 0.27x |
| Software receiver | Sound of one HE-AAC service from ETI | synwave-rx | 0.0112 | 0.99 | 2.4 | 2.4 | - | - |
|  |  | dablin | 0.0130 | 0.04 | 7.5 | 8.9 | 0.86x | 0.33x |
| Software receiver | Sound of one HE-AAC v2 service from ETI | synwave-rx | 0.0102 | 1.00 | 2.5 | 2.5 | - | - |
|  |  | dablin | 0.0117 | 0.04 | 7.6 | 8.9 | 0.87x | 0.33x |
| Demodulator | I/Q recording to ETI, clean signal | synwave-iq2eti | 0.0518 | 1.02 | 12.4 | 12.4 | - | - |
|  |  | dab2eti | 0.114 | 0.16 | 15.7 | 15.7 | 0.45x | 0.79x |
|  |  | eti-cmdline | 0.0893 | 0.12 | 25.9 | 26.1 | 0.58x | 0.48x |

- Modulator, ETI to I/Q at 2.048 MS/s, with FIR filter: each with its own default filter.
- Programme data, AAC LC 128 kbit/s with dynamic label and slideshow: two processes against one; the slide is small and sent as it is.
- Stream analyzer, Read five minutes of ETI with 32 services: the two print different reports, both thrown away.
- Software receiver, Sound of one LC service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one Layer II service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one HE-AAC service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one HE-AAC v2 service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Demodulator, I/Q recording to ETI, clean signal: the other two are made for a tuner: they keep to real time and need seconds to lock. dab2eti: its Viterbi decoder is compiled for the 64-bit words of this processor, which its source gives to x86-64 only. Right frames of 2500: synwave-iq2eti 2485, dab2eti 2440, eti-cmdline 2395.

## Figures on x86-64

INTEL(R) XEON(R) PLATINUM 8573C, 4 logical processors.

| Piece | Function | Program | CPU s per s of signal | Most cores at once | Memory held MB | Memory peak MB | SYNWAVE / this: CPU | SYNWAVE / this: memory |
|---|---|---|---|---|---|---|---|---|
| Multiplexer | ETI of a multiplex, 4 services | synwave-muxd | 0.00023 | 0.98 | 5.1 | 5.1 | - | - |
|  |  | ODR-DabMux | 0.00076 | 1.04 | 12.3 | 13.0 | 0.30x | 0.42x |
| Multiplexer | ETI of a multiplex, 32 services | synwave-muxd | 0.00071 | 1.02 | 6.0 | 6.0 | - | - |
|  |  | ODR-DabMux | 0.0019 | 1.05 | 12.8 | 13.5 | 0.37x | 0.47x |
| Modulator | ETI to I/Q at 2.048 MS/s, without FIR filter | synwave-dabmod | 0.0093 | 0.98 | 7.0 | 7.0 | - | - |
|  |  | ODR-DabMod | 0.0242 | 1.41 | 28.8 | 28.8 | 0.39x | 0.24x |
| Modulator | ETI to I/Q at 2.048 MS/s, with FIR filter | synwave-dabmod | 0.0217 | 1.01 | 10.0 | 11.4 | - | - |
|  |  | ODR-DabMod | 0.0482 | 2.03 | 37.4 | 37.4 | 0.45x | 0.27x |
| Audio encoder | DAB+ AAC LC 128 kbit/s | synwave-encoderd | 0.0155 | 1.00 | 8.9 | 8.9 | - | - |
|  |  | ODR-AudioEnc | 0.0132 | 0.06 | 12.4 | 13.3 | 1.18x | 0.72x |
| Audio encoder | DAB+ HE-AAC 64 kbit/s | synwave-encoderd | 0.0103 | 0.98 | 8.2 | 8.4 | - | - |
|  |  | ODR-AudioEnc | 0.0147 | 0.08 | 12.5 | 13.3 | 0.70x | 0.66x |
| Audio encoder | DAB+ HE-AAC v2 32 kbit/s | synwave-encoderd | 0.0072 | 0.98 | 9.5 | 9.5 | - | - |
|  |  | ODR-AudioEnc | 0.0080 | 0.06 | 12.5 | 13.5 | 0.90x | 0.76x |
| Audio encoder | DAB Layer II 128 kbit/s | synwave-encoderd | 0.0068 | 1.00 | 7.1 | 7.1 | - | - |
|  |  | ODR-AudioEnc | 0.0077 | 0.04 | 11.6 | 12.7 | 0.89x | 0.61x |
| Programme data | AAC LC 128 kbit/s with dynamic label and slideshow | synwave-encoderd with PAD | 0.0153 | 0.99 | 9.0 | 9.1 | - | - |
|  |  | ODR-AudioEnc + ODR-PadEnc | 0.0157 | 0.08 | 27.1 | 27.1 | 0.98x | 0.33x |
| Stream analyzer | Read five minutes of ETI with 32 services | synwave inspector (Python) | 0.0035 | 1.02 | 12.6 | 12.9 | - | - |
|  |  | etisnoop | 0.0102 | 1.02 | 4.9 | 5.0 | 0.34x | 2.58x |
| Software receiver | Sound of one LC service from ETI | synwave-rx | 0.0037 | 1.00 | 2.9 | 3.0 | - | - |
|  |  | dablin | 0.0050 | 0.02 | 8.6 | 9.4 | 0.73x | 0.34x |
| Software receiver | Sound of one Layer II service from ETI | synwave-rx | 0.00083 | 1.00 | 2.6 | 2.6 | - | - |
|  |  | dablin | 0.0018 | 0.04 | 8.6 | 9.6 | 0.45x | 0.30x |
| Software receiver | Sound of one HE-AAC service from ETI | synwave-rx | 0.0087 | 0.98 | 3.0 | 3.0 | - | - |
|  |  | dablin | 0.0100 | 0.02 | 8.7 | 9.5 | 0.87x | 0.35x |
| Software receiver | Sound of one HE-AAC v2 service from ETI | synwave-rx | 0.0082 | 1.00 | 3.1 | 3.1 | - | - |
|  |  | dablin | 0.0093 | 0.04 | 8.8 | 9.4 | 0.87x | 0.36x |
| Demodulator | I/Q recording to ETI, clean signal | synwave-iq2eti | 0.0608 | 1.02 | 12.9 | 12.9 | - | - |
|  |  | dab2eti | 0.133 | 0.18 | 17.7 | 17.7 | 0.46x | 0.73x |
|  |  | eti-cmdline | 0.147 | 0.18 | 26.6 | 26.7 | 0.41x | 0.48x |

- Modulator, ETI to I/Q at 2.048 MS/s, with FIR filter: each with its own default filter.
- Programme data, AAC LC 128 kbit/s with dynamic label and slideshow: two processes against one; the slide is small and sent as it is.
- Stream analyzer, Read five minutes of ETI with 32 services: the two print different reports, both thrown away.
- Software receiver, Sound of one LC service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one Layer II service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one HE-AAC service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one HE-AAC v2 service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Demodulator, I/Q recording to ETI, clean signal: the other two are made for a tuner: they keep to real time and need seconds to lock. Right frames of 2500: synwave-iq2eti 2485, dab2eti 2440, eti-cmdline 2395.

## Versions of the run

- SYNWAVE-ENCODER `e972b0489372`
- SYNWAVE-MUX `90cbc1b6281b`
- SYNWAVE-RF `6338bf84a5d2`
- SYNWAVE-RF-ANALYZER `205887304948`
- SYNWAVE-TOOLS `ca079ed3347d`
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

On Ubuntu 24.04 that may be thrown away, x86-64 or ARM64:

```sh
bash tools/community/setup.sh build/resources/tools
sudo apt-get install --yes time
python3 tools/resources/bench.py --work build/resources --out docs/resources/$(uname -m).json
python3 tools/resources/resource_report.py
```

`--only mux,encoder` runs some sections and `--repeat` sets the runs of each program. The workflow `Resource bench` does the same on both processors: by hand, or on a pull request that changes `tools/resources/`.
