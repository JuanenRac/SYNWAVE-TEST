# Processor and memory beside the community programs

Each piece of SYNWAVE's DAB chain and the community program that does the same work, on the same input and the same machine. **Simulated data in files on a shared runner of GitHub: no radio and none of SYNWAVE's hardware; neither a CM5 nor a CM7S has been measured.** What each program can do is in [COMMUNITY.md](COMMUNITY.md). This page is written by `tools/resources/resource_report.py`; do not edit it by hand.

- **CPU s per s of signal**: processor time (user and system, all cores) divided by the length of the signal; 0.01 is one hundredth of a core in real time. Median of the runs.
- **Most cores at once**: the busiest half second. A program that goes as fast as it can shows about 1 per thread that works.
- **Memory held**: resident memory of all its processes, median over the second half of the run. **Memory peak**: the most it held.
- Memory includes the shared libraries each program loads.

## Behind in processor time, by what fixing it gains

`Instances`: how many a computer runs for four multiplexes of 32 services; the gain is the difference times that. Differences under 5 % are left out.

Nothing measured takes more than the community program.

## Behind in memory, by what fixing it gains

Nothing measured takes more than the community program.

No run has been recorded yet.

## Repeating it

On Ubuntu 24.04 that may be thrown away, x86-64 or ARM64:

```sh
bash tools/community/setup.sh build/resources/tools
sudo apt-get install --yes time
python3 tools/resources/bench.py --work build/resources --out docs/resources/$(uname -m).json
python3 tools/resources/resource_report.py
```

`--only mux,encoder` runs some sections and `--repeat` sets the runs of each program. The workflow `Resource bench` does the same on both processors: by hand, or on a pull request that changes `tools/resources/`.
