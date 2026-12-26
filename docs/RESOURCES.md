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
| ARM64 | Audio encoder | DAB Layer II 128 kbit/s | ODR-AudioEnc | 0.0118 | 0.0067 | 1.77x | 128 | 0.661 |
| x86-64 | Audio encoder | DAB Layer II 128 kbit/s | ODR-AudioEnc | 0.0088 | 0.0067 | 1.32x | 128 | 0.277 |
| ARM64 | Audio encoder | DAB+ AAC LC 128 kbit/s | ODR-AudioEnc | 0.0120 | 0.0100 | 1.20x | 128 | 0.256 |

## Behind in memory, by what fixing it gains

| Processor | Piece | Function | Against | SYNWAVE | Community | Ratio | Instances | MB saved |
|---|---|---|---|---|---|---|---|---|
| x86-64 | Stream analyzer | Read five minutes of ETI with 32 services | etisnoop | 12.6 | 4.9 | 2.59x | 1 | 7.7 |
| ARM64 | Stream analyzer | Read five minutes of ETI with 32 services | etisnoop | 11.7 | 4.2 | 2.77x | 1 | 7.5 |

## Figures on ARM64

Neoverse-N2, 4 logical processors.

| Piece | Function | Program | CPU s per s of signal | Most cores at once | Memory held MB | Memory peak MB | SYNWAVE / this: CPU | SYNWAVE / this: memory |
|---|---|---|---|---|---|---|---|---|
| Multiplexer | ETI of a multiplex, 4 services | synwave-muxd | 0.00047 | 1.02 | 4.3 | 4.3 | - | - |
|  |  | ODR-DabMux | 0.00065 | 1.03 | 11.4 | 12.6 | 0.72x | 0.38x |
| Multiplexer | ETI of a multiplex, 32 services | synwave-muxd | 0.0014 | 1.02 | 5.2 | 5.2 | - | - |
|  |  | ODR-DabMux | 0.0017 | 1.05 | 11.8 | 13.1 | 0.80x | 0.44x |
| Modulator | ETI to I/Q at 2.048 MS/s, without FIR filter | synwave-dabmod | 0.0093 | 0.98 | 6.5 | 6.5 | - | - |
|  |  | ODR-DabMod | 0.0907 | 1.37 | 15.4 | 29.5 | 0.10x | 0.42x |
| Modulator | ETI to I/Q at 2.048 MS/s, with FIR filter | synwave-dabmod | 0.0350 | 1.03 | 9.5 | 11.0 | - | - |
|  |  | ODR-DabMod | 0.151 | 1.45 | 37.0 | 37.0 | 0.23x | 0.26x |
| Audio encoder | DAB+ AAC LC 128 kbit/s | synwave-encoderd | 0.0120 | 0.99 | 8.1 | 8.2 | - | - |
|  |  | ODR-AudioEnc | 0.0100 | 0.04 | 11.0 | 12.7 | 1.20x | 0.73x |
| Audio encoder | DAB+ HE-AAC 64 kbit/s | synwave-encoderd | 0.0090 | 1.00 | 7.3 | 7.5 | - | - |
|  |  | ODR-AudioEnc | 0.0120 | 0.08 | 11.1 | 12.7 | 0.75x | 0.66x |
| Audio encoder | DAB+ HE-AAC v2 32 kbit/s | synwave-encoderd | 0.0075 | 0.98 | 8.6 | 8.7 | - | - |
|  |  | ODR-AudioEnc | 0.0083 | 0.06 | 11.1 | 12.8 | 0.90x | 0.78x |
| Audio encoder | DAB Layer II 128 kbit/s | synwave-encoderd | 0.0118 | 1.00 | 6.2 | 6.3 | - | - |
|  |  | ODR-AudioEnc | 0.0067 | 0.04 | 10.2 | 11.8 | 1.77x | 0.61x |
| Programme data | AAC LC 128 kbit/s with dynamic label and slideshow | synwave-encoderd with PAD | 0.0122 | 1.00 | 8.1 | 8.2 | - | - |
|  |  | ODR-AudioEnc + ODR-PadEnc | 0.0117 | 0.06 | 24.0 | 24.0 | 1.04x | 0.34x |
| Stream analyzer | Read five minutes of ETI with 32 services | synwave inspector (Python) | 0.0030 | 0.99 | 11.7 | 12.0 | - | - |
|  |  | etisnoop | 0.0101 | 1.02 | 4.2 | 4.3 | 0.30x | 2.77x |
| Software receiver | Sound of one LC service from ETI | synwave-rx | 0.0035 | 1.00 | 2.3 | 2.3 | - | - |
|  |  | dablin | 0.0050 | 0.02 | 7.4 | 8.8 | 0.70x | 0.31x |
| Software receiver | Sound of one Layer II service from ETI | synwave-rx | 0.00067 | 0.80 | 1.9 | 1.9 | - | - |
|  |  | dablin | 0.0025 | 0.04 | 7.4 | 8.9 | 0.27x | 0.26x |
| Software receiver | Sound of one HE-AAC service from ETI | synwave-rx | 0.0112 | 0.99 | 2.4 | 2.4 | - | - |
|  |  | dablin | 0.0128 | 0.02 | 7.5 | 9.0 | 0.87x | 0.32x |
| Software receiver | Sound of one HE-AAC v2 service from ETI | synwave-rx | 0.0102 | 1.00 | 2.4 | 2.4 | - | - |
|  |  | dablin | 0.0115 | 0.02 | 7.5 | 8.9 | 0.88x | 0.32x |
| Demodulator | I/Q recording to ETI, clean signal | synwave-iq2eti | 0.0517 | 1.02 | 12.4 | 12.4 | - | - |
|  |  | eti-cmdline | 0.0885 | 0.12 | 25.9 | 26.1 | 0.58x | 0.48x |

- Modulator, ETI to I/Q at 2.048 MS/s, with FIR filter: each with its own default filter.
- Programme data, AAC LC 128 kbit/s with dynamic label and slideshow: two processes against one; the slide is small and sent as it is.
- Stream analyzer, Read five minutes of ETI with 32 services: the two print different reports, both thrown away.
- Software receiver, Sound of one LC service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one Layer II service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one HE-AAC service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Software receiver, Sound of one HE-AAC v2 service from ETI: dablin keeps to real time, the receiver goes as fast as it can.
- Demodulator, I/Q recording to ETI, clean signal: the other two are made for a tuner: they keep to real time and need seconds to lock. Right frames of 2500: synwave-iq2eti 2485, dab2eti 0, eti-cmdline 2395.

Could not be measured:

- Demodulator: I/Q recording to ETI, clean signal: dab2eti: dab2eti: only 0 of 2500 frames came out right: {'dab2eti': {'rss_peak_kb': 15084, 'cpu_s': 4.27}}

## Figures on x86-64

Intel(R) Xeon(R) 6975P-C, 4 logical processors.

| Piece | Function | Program | CPU s per s of signal | Most cores at once | Memory held MB | Memory peak MB | SYNWAVE / this: CPU | SYNWAVE / this: memory |
|---|---|---|---|---|---|---|---|---|
| Multiplexer | ETI of a multiplex, 4 services | synwave-muxd | 0.00048 | 1.01 | 5.1 | 5.1 | - | - |
|  |  | ODR-DabMux | 0.00055 | 1.03 | 12.6 | 13.2 | 0.86x | 0.40x |
| Multiplexer | ETI of a multiplex, 32 services | synwave-muxd | 0.0014 | 1.03 | 6.0 | 6.0 | - | - |
|  |  | ODR-DabMux | 0.0014 | 1.05 | 13.0 | 13.7 | 0.98x | 0.46x |
| Modulator | ETI to I/Q at 2.048 MS/s, without FIR filter | synwave-dabmod | 0.0073 | 0.98 | 7.0 | 7.0 | - | - |
|  |  | ODR-DabMod | 0.0210 | 1.33 | 30.1 | 30.1 | 0.35x | 0.23x |
| Modulator | ETI to I/Q at 2.048 MS/s, with FIR filter | synwave-dabmod | 0.0165 | 1.00 | 10.1 | 11.5 | - | - |
|  |  | ODR-DabMod | 0.0372 | 1.99 | 37.6 | 37.6 | 0.44x | 0.27x |
| Audio encoder | DAB+ AAC LC 128 kbit/s | synwave-encoderd | 0.0113 | 0.99 | 8.9 | 9.0 | - | - |
|  |  | ODR-AudioEnc | 0.0120 | 0.06 | 12.4 | 13.2 | 0.94x | 0.72x |
| Audio encoder | DAB+ HE-AAC 64 kbit/s | synwave-encoderd | 0.0077 | 0.98 | 8.2 | 8.4 | - | - |
|  |  | ODR-AudioEnc | 0.0128 | 0.08 | 12.4 | 13.5 | 0.60x | 0.66x |
| Audio encoder | DAB+ HE-AAC v2 32 kbit/s | synwave-encoderd | 0.0055 | 0.97 | 9.4 | 9.5 | - | - |
|  |  | ODR-AudioEnc | 0.0077 | 0.06 | 12.5 | 13.4 | 0.72x | 0.76x |
| Audio encoder | DAB Layer II 128 kbit/s | synwave-encoderd | 0.0088 | 1.00 | 7.1 | 7.1 | - | - |
|  |  | ODR-AudioEnc | 0.0067 | 0.04 | 11.6 | 12.6 | 1.32x | 0.61x |
| Programme data | AAC LC 128 kbit/s with dynamic label and slideshow | synwave-encoderd with PAD | 0.0115 | 1.00 | 9.0 | 9.1 | - | - |
|  |  | ODR-AudioEnc + ODR-PadEnc | 0.0138 | 0.08 | 27.3 | 27.3 | 0.83x | 0.33x |
| Stream analyzer | Read five minutes of ETI with 32 services | synwave inspector (Python) | 0.0026 | 1.00 | 12.6 | 13.0 | - | - |
|  |  | etisnoop | 0.0077 | 1.02 | 4.9 | 5.0 | 0.34x | 2.59x |
| Software receiver | Sound of one LC service from ETI | synwave-rx | 0.0025 | 0.94 | 2.9 | 2.9 | - | - |
|  |  | dablin | 0.0040 | 0.04 | 8.6 | 9.5 | 0.62x | 0.33x |
| Software receiver | Sound of one Layer II service from ETI | synwave-rx | 0.00067 | 1.00 | 2.5 | 2.6 | - | - |
|  |  | dablin | 0.0028 | 0.04 | 8.7 | 9.7 | 0.24x | 0.29x |
| Software receiver | Sound of one HE-AAC service from ETI | synwave-rx | 0.0063 | 0.97 | 3.0 | 3.0 | - | - |
|  |  | dablin | 0.0082 | 0.04 | 8.7 | 9.4 | 0.78x | 0.34x |
| Software receiver | Sound of one HE-AAC v2 service from ETI | synwave-rx | 0.0058 | 0.97 | 3.1 | 3.1 | - | - |
|  |  | dablin | 0.0080 | 0.04 | 8.7 | 9.5 | 0.73x | 0.35x |
| Demodulator | I/Q recording to ETI, clean signal | synwave-iq2eti | 0.0455 | 1.01 | 12.9 | 12.9 | - | - |
|  |  | dab2eti | 0.102 | 0.14 | 17.8 | 17.9 | 0.45x | 0.73x |
|  |  | eti-cmdline | 0.105 | 0.14 | 26.6 | 26.8 | 0.43x | 0.49x |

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
- SYNWAVE-TOOLS `1f1bb11e8a34`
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
