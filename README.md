# Quantum Split SMT

This repository contains the Z3 solver by Eitan Zahavi and Yuval Idan and the two example circuits from [Quantum Circuit Cutting: Complexity and Optimization](https://arxiv.org/abs/2604.23700).

The solver tries increasing numbers of partitions up to the limit given by `-p`. For the first feasible partition count, it minimizes the number of wire cuts. Each partition must be connected when edge directions are ignored. Its qubit budget includes both primary inputs and incoming cut edges.

## Installation

Use Python 3.11 and install Graphviz, including its development headers and the `dot` executable. On Debian or Ubuntu, the system packages are `graphviz`, `libgraphviz-dev`, `python3-dev`, `python3-venv` and `build-essential`. On macOS with Homebrew, run `brew install graphviz`.

From the repository root, create a virtual environment.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If the PyGraphviz build cannot locate Homebrew's Graphviz headers or libraries, use the following command in the same environment.

```sh
CFLAGS="-I$(brew --prefix graphviz)/include" LDFLAGS="-L$(brew --prefix graphviz)/lib" python -m pip install -r requirements.txt
```

## Reproduce the paper examples

Both examples use at most two partitions with at most four qubits each. Run the following commands from the repository root.

```sh
python src/try_partition.py -e test/fixtures/product_state.txt -q 4 -p 2
python src/try_partition.py -e test/fixtures/entangled_state.txt -q 4 -p 2
```

Close the initial graph window to start optimization. The second window shows the partitioned graph with crossing edges in orange. For a terminal without a display, set `export MPLBACKEND=Agg` before running the commands.

- **Figure 6, product state.** The minimum is **0 cuts** with two partitions.
- **Figure 7, entangled state.** The minimum is **1 cut** with two partitions.

The first attempt uses a single partition, so an initial infeasibility message is expected. The successful result appears on the line containing `minimum total splits`. Partition numbers and colors can vary between solutions.

## Input format

Each non-comment line describes a directed edge. Use three whitespace-separated fields, for example `I1 Paulix1 D`. The first two fields are the source and target. The parser expects a third field and ignores its value. Repeated edges are allowed. Label primary inputs and outputs with matching indices such as `I1` and `O1`.

The default optimization mode requires each partition to contain at least one input and output with the same index. Add `-a` to relax this condition. The plotting utility supports up to five partition colors.
