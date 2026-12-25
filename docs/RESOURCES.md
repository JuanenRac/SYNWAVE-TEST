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
| x86-64 | Audio encoder | DAB Layer II 128 kbit/s | ODR-AudioEnc | 0.0138 | 0.0097 | 1.43x | 128 | 0.533 |
| ARM64 | Audio encoder | DAB Layer II 128 kbit/s | ODR-AudioEnc | 0.0118 | 0.0087 | 1.37x | 128 | 0.405 |
| ARM64 | Audio encoder | DAB+ AAC LC 128 kbit/s | ODR-AudioEnc | 0.0122 | 0.0115 | 1.06x | 128 | 0.0853 |
| x86-64 | Software receiver | Sound of one Layer II service from ETI | dablin | 0.0298 | 0.0022 | 13.77x | 1 | 0.0277 |
| ARM64 | Software receiver | Sound of one Layer II service from ETI | dablin | 0.0265 | 0.0027 | 9.94x | 1 | 0.0238 |
| x86-64 | Software receiver | Sound of one LC service from ETI | dablin | 0.0117 | 0.0063 | 1.84x | 1 | 0.0053 |
| ARM64 | Software receiver | Sound of one LC service from ETI | dablin | 0.0098 | 0.0053 | 1.84x | 1 | 0.0045 |
| ARM64 | Software receiver | Sound of one HE-AAC service from ETI | dablin | 0.0167 | 0.0133 | 1.25x | 1 | 0.0033 |
| ARM64 | Software receiver | Sound of one HE-AAC v2 service from ETI | dablin | 0.0152 | 0.0122 | 1.25x | 1 | 0.0030 |
| x86-64 | Software receiver | Sound of one HE-AAC service from ETI | dablin | 0.0178 | 0.0148 | 1.20x | 1 | 0.0030 |
| x86-64 | Software receiver | Sound of one HE-AAC v2 service from ETI | dablin | 0.0165 | 0.0138 | 1.19x | 1 | 0.0027 |

## Behind in memory, by what fixing it gains

| Processor | Piece | Function | Against | SYNWAVE | Community | Ratio | Instances | MB saved |
|---|---|---|---|---|---|---|---|---|
| x86-64 | Software receiver | Sound of one HE-AAC service from ETI | dablin | 34.7 | 8.5 | 4.06x | 1 | 26.2 |
| x86-64 | Software receiver | Sound of one HE-AAC v2 service from ETI | dablin | 34.8 | 8.6 | 4.03x | 1 | 26.1 |
| x86-64 | Software receiver | Sound of one LC service from ETI | dablin | 34.6 | 8.5 | 4.06x | 1 | 26.1 |
| x86-64 | Software receiver | Sound of one Layer II service from ETI | dablin | 34.6 | 8.6 | 4.03x | 1 | 26.0 |
| ARM64 | Software receiver | Sound of one Layer II service from ETI | dablin | 33.1 | 7.4 | 4.47x | 1 | 25.7 |
| ARM64 | Software receiver | Sound of one LC service from ETI | dablin | 33.0 | 7.4 | 4.49x | 1 | 25.7 |
| ARM64 | Software receiver | Sound of one HE-AAC service from ETI | dablin | 33.2 | 7.5 | 4.42x | 1 | 25.7 |
| ARM64 | Software receiver | Sound of one HE-AAC v2 service from ETI | dablin | 33.2 | 7.6 | 4.40x | 1 | 25.6 |
| x86-64 | Stream analyzer | Read five minutes of ETI with 32 services | etisnoop | 13.6 | 4.7 | 2.87x | 1 | 8.9 |
| ARM64 | Stream analyzer | Read five minutes of ETI with 32 services | etisnoop | 12.8 | 4.2 | 3.03x | 1 | 8.6 |

## Figures on ARM64

Neoverse-N2, 4 logical processors.

| Piece | Function | Program | CPU s per s of signal | Most cores at once | Memory held MB | Memory peak MB | SYNWAVE / this: CPU | SYNWAVE / this: memory |
|---|---|---|---|---|---|---|---|---|
| Multiplexer | ETI of a multiplex, 4 services | synwave-muxd | 0.00047 | 1.01 | 4.3 | 4.3 | - | - |
|  |  | ODR-DabMux | 0.00065 | 1.03 | 11.3 | 12.4 | 0.72x | 0.38x |
| Multiplexer | ETI of a multiplex, 32 services | synwave-muxd | 0.0014 | 1.03 | 5.2 | 5.2 | - | - |
|  |  | ODR-DabMux | 0.0017 | 1.05 | 11.7 | 12.9 | 0.80x | 0.44x |
| Modulator | ETI to I/Q at 2.048 MS/s, without FIR filter | synwave-dabmod | 0.0095 | 0.98 | 6.5 | 6.5 | - | - |
|  |  | ODR-DabMod | 0.0912 | 1.38 | 15.4 | 30.4 | 0.10x | 0.42x |
| Modulator | ETI to I/Q at 2.048 MS/s, with FIR filter | synwave-dabmod | 0.0353 | 1.01 | 9.5 | 11.0 | - | - |
|  |  | ODR-DabMod | 0.152 | 1.44 | 37.0 | 37.0 | 0.23x | 0.26x |
| Audio encoder | DAB+ AAC LC 128 kbit/s | synwave-encoderd | 0.0122 | 0.99 | 8.1 | 8.2 | - | - |
|  |  | ODR-AudioEnc | 0.0115 | 0.06 | 11.0 | 12.5 | 1.06x | 0.74x |
| Audio encoder | DAB+ HE-AAC 64 kbit/s | synwave-encoderd | 0.0090 | 1.00 | 7.4 | 7.5 | - | - |
|  |  | ODR-AudioEnc | 0.0132 | 0.08 | 11.0 | 12.6 | 0.68x | 0.67x |
| Audio encoder | DAB+ HE-AAC v2 32 kbit/s | synwave-encoderd | 0.0077 | 1.00 | 8.6 | 8.7 | - | - |
|  |  | ODR-AudioEnc | 0.0093 | 0.06 | 11.0 | 12.5 | 0.82x | 0.78x |
| Audio encoder | DAB Layer II 128 kbit/s | synwave-encoderd | 0.0118 | 0.99 | 6.3 | 6.3 | - | - |
|  |  | ODR-AudioEnc | 0.0087 | 0.04 | 10.1 | 11.7 | 1.37x | 0.62x |
| Programme data | AAC LC 128 kbit/s with dynamic label and slideshow | synwave-encoderd with PAD | 0.0123 | 1.00 | 8.1 | 8.2 | - | - |
|  |  | ODR-AudioEnc + ODR-PadEnc | 0.0153 | 0.08 | 23.9 | 23.9 | 0.80x | 0.34x |
| Stream analyzer | Read five minutes of ETI with 32 services | synwave inspector (Python) | 0.0031 | 1.00 | 12.8 | 13.0 | - | - |
|  |  | etisnoop | 0.0102 | 1.03 | 4.2 | 4.3 | 0.30x | 3.03x |
| Software receiver | Sound of one LC service from ETI | synwave receiver (Python) | 0.0098 | 1.00 | 33.0 | 33.1 | - | - |
|  |  | dablin | 0.0053 | 0.04 | 7.4 | 8.9 | 1.84x | 4.49x |
| Software receiver | Sound of one Layer II service from ETI | synwave receiver (Python) | 0.0265 | 1.02 | 33.1 | 33.1 | - | - |
|  |  | dablin | 0.0027 | 0.04 | 7.4 | 8.8 | 9.94x | 4.47x |
| Software receiver | Sound of one HE-AAC service from ETI | synwave receiver (Python) | 0.0167 | 1.01 | 33.2 | 33.2 | - | - |
|  |  | dablin | 0.0133 | 0.02 | 7.5 | 8.9 | 1.25x | 4.42x |
| Software receiver | Sound of one HE-AAC v2 service from ETI | synwave receiver (Python) | 0.0152 | 0.99 | 33.2 | 33.2 | - | - |
|  |  | dablin | 0.0122 | 0.04 | 7.6 | 9.0 | 1.25x | 4.40x |
| Demodulator | I/Q recording to ETI, clean signal | synwave-iq2eti | 0.0523 | 1.03 | 12.4 | 12.4 | - | - |
|  |  | eti-cmdline | 0.0963 | 0.12 | 25.9 | 26.1 | 0.54x | 0.48x |

- Modulator, ETI to I/Q at 2.048 MS/s, with FIR filter: each with its own default filter.
- Programme data, AAC LC 128 kbit/s with dynamic label and slideshow: two processes against one; the slide is small and sent as it is.
- Stream analyzer, Read five minutes of ETI with 32 services: the two print different reports, both thrown away.
- Software receiver, Sound of one LC service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one Layer II service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one HE-AAC service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one HE-AAC v2 service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Demodulator, I/Q recording to ETI, clean signal: the other two are made for a tuner: they keep to real time and need seconds to lock. Right frames of 2500: synwave-iq2eti 2485, dab2eti 0, eti-cmdline 2395.

Could not be measured:

- Demodulator: I/Q recording to ETI, clean signal: dab2eti: dab2eti: only 0 of 2500 frames came out right: {'dab2eti': {'rss_peak_kb': 15072, 'cpu_s': 4.35}}

## Figures on x86-64

AMD EPYC 7763 64-Core Processor, 4 logical processors.

| Piece | Function | Program | CPU s per s of signal | Most cores at once | Memory held MB | Memory peak MB | SYNWAVE / this: CPU | SYNWAVE / this: memory |
|---|---|---|---|---|---|---|---|---|
| Multiplexer | ETI of a multiplex, 4 services | synwave-muxd | 0.00052 | 1.03 | 5.0 | 5.0 | - | - |
|  |  | ODR-DabMux | 0.00082 | 1.03 | 12.3 | 12.7 | 0.63x | 0.40x |
| Multiplexer | ETI of a multiplex, 32 services | synwave-muxd | 0.0015 | 1.03 | 5.8 | 5.8 | - | - |
|  |  | ODR-DabMux | 0.0022 | 1.07 | 12.9 | 13.5 | 0.65x | 0.45x |
| Modulator | ETI to I/Q at 2.048 MS/s, without FIR filter | synwave-dabmod | 0.0087 | 1.00 | 6.9 | 6.9 | - | - |
|  |  | ODR-DabMod | 0.0220 | 1.42 | 28.6 | 28.7 | 0.39x | 0.24x |
| Modulator | ETI to I/Q at 2.048 MS/s, with FIR filter | synwave-dabmod | 0.0183 | 1.02 | 9.8 | 11.3 | - | - |
|  |  | ODR-DabMod | 0.0548 | 1.65 | 37.5 | 37.5 | 0.33x | 0.26x |
| Audio encoder | DAB+ AAC LC 128 kbit/s | synwave-encoderd | 0.0147 | 0.99 | 8.8 | 8.9 | - | - |
|  |  | ODR-AudioEnc | 0.0168 | 0.06 | 12.4 | 13.3 | 0.87x | 0.71x |
| Audio encoder | DAB+ HE-AAC 64 kbit/s | synwave-encoderd | 0.0105 | 0.98 | 8.0 | 8.1 | - | - |
|  |  | ODR-AudioEnc | 0.0182 | 0.10 | 12.3 | 13.1 | 0.58x | 0.65x |
| Audio encoder | DAB+ HE-AAC v2 32 kbit/s | synwave-encoderd | 0.0068 | 1.00 | 9.3 | 9.4 | - | - |
|  |  | ODR-AudioEnc | 0.0107 | 0.08 | 12.4 | 13.2 | 0.64x | 0.75x |
| Audio encoder | DAB Layer II 128 kbit/s | synwave-encoderd | 0.0138 | 0.99 | 6.9 | 6.9 | - | - |
|  |  | ODR-AudioEnc | 0.0097 | 0.06 | 11.4 | 12.4 | 1.43x | 0.61x |
| Programme data | AAC LC 128 kbit/s with dynamic label and slideshow | synwave-encoderd with PAD | 0.0145 | 0.99 | 8.8 | 8.9 | - | - |
|  |  | ODR-AudioEnc + ODR-PadEnc | 0.0190 | 0.08 | 26.5 | 26.5 | 0.76x | 0.33x |
| Stream analyzer | Read five minutes of ETI with 32 services | synwave inspector (Python) | 0.0041 | 1.02 | 13.6 | 13.9 | - | - |
|  |  | etisnoop | 0.0107 | 1.02 | 4.7 | 4.9 | 0.38x | 2.87x |
| Software receiver | Sound of one LC service from ETI | synwave receiver (Python) | 0.0117 | 1.00 | 34.6 | 34.6 | - | - |
|  |  | dablin | 0.0063 | 0.04 | 8.5 | 9.2 | 1.84x | 4.06x |
| Software receiver | Sound of one Layer II service from ETI | synwave receiver (Python) | 0.0298 | 1.03 | 34.6 | 34.6 | - | - |
|  |  | dablin | 0.0022 | 0.04 | 8.6 | 9.4 | 13.77x | 4.03x |
| Software receiver | Sound of one HE-AAC service from ETI | synwave receiver (Python) | 0.0178 | 1.02 | 34.7 | 34.7 | - | - |
|  |  | dablin | 0.0148 | 0.04 | 8.5 | 9.3 | 1.20x | 4.06x |
| Software receiver | Sound of one HE-AAC v2 service from ETI | synwave receiver (Python) | 0.0165 | 1.00 | 34.8 | 34.8 | - | - |
|  |  | dablin | 0.0138 | 0.02 | 8.6 | 9.5 | 1.19x | 4.03x |
| Demodulator | I/Q recording to ETI, clean signal | synwave-iq2eti | 0.0557 | 1.02 | 12.8 | 12.9 | - | - |
|  |  | dab2eti | 0.131 | 0.18 | 17.5 | 17.6 | 0.43x | 0.73x |
|  |  | eti-cmdline | 0.124 | 0.16 | 26.5 | 26.5 | 0.45x | 0.48x |

- Modulator, ETI to I/Q at 2.048 MS/s, with FIR filter: each with its own default filter.
- Programme data, AAC LC 128 kbit/s with dynamic label and slideshow: two processes against one; the slide is small and sent as it is.
- Stream analyzer, Read five minutes of ETI with 32 services: the two print different reports, both thrown away.
- Software receiver, Sound of one LC service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one Layer II service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one HE-AAC service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one HE-AAC v2 service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Demodulator, I/Q recording to ETI, clean signal: the other two are made for a tuner: they keep to real time and need seconds to lock. Right frames of 2500: synwave-iq2eti 2485, dab2eti 2440, eti-cmdline 2395.

## Versions of the run

- SYNWAVE-ENCODER `8c2371cabbb1`
- SYNWAVE-MUX `09217615d188`
- SYNWAVE-RF `6338bf84a5d2`
- SYNWAVE-RF-ANALYZER `6ba1da1fd4f0`
- SYNWAVE-TOOLS `aa0b8fd2dfbc`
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
