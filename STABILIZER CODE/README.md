# [[4,2,2]] Error Detection on IBM Quantum

A test of whether a small error-detecting code lowers the error on a real quantum computer.

**[See the full results](docs/results.md)** (method and analysis in [details](docs/details.md))

![Error of nine circuits with and without the code: lower with the code for four, higher for one, not resolved for four](docs/images/errors.png)

*Main run on `ibm_marrakesh`, 25,000 shots per circuit. Error is the distance from the ideal output. For "Bell, then S and H" the two intervals are separate by only 0.04 percentage points.*

## Question

Gottesman ([arXiv:1610.03507](https://arxiv.org/abs/1610.03507)) proposed a test for small devices: a code passes if it lowers the error in **every** circuit tried.
I ran that test on an IBM quantum computer with the [[4,2,2]] code.

## Method

- **Code:** two logical qubits are stored in four physical qubits, and shots that show an error are thrown away.
- **Comparison:** nine small circuits, each run with and without the code in the same job, in random order.
- **Change from the paper:** the paper's |00⟩ circuit does not fit IBM's qubit layout, so I used a version that needs no SWAP gates.

## Result

- **Not passed:** for |00⟩ the error was higher with the code (0.25%) than without it (0.06%).
- **Where the code helped:** four circuits had a lower error, for example 0.26% instead of 1.16% when both qubits are flipped.
- **Not resolved:** for the other four circuits, the errors were too small to separate from sampling noise.
- **Paper's own circuit:** with the SWAP gates it needs here, its error was about twice as high (0.49% against 0.25%).

## What I learned

- **Why |00⟩ lost, most likely:** these qubits misread 1 as 0 far more often than 0 as 1. Without the code, |00⟩ reads only 0s, so it has almost no error to remove.
- **Check the device yourself:** one qubit listed at 0.2% readout error misread 8% of its 1s. I excluded that whole run and measured every qubit before the next one.

## Verification

- **Faults:** I simulated every possible single fault in each circuit. None went undetected with the code, except in the SWAP version (14 of 377).
- **Data:** raw counts are never edited, and every number can be recomputed from [data](data). 119 automated tests check the code.

## Limitations

- This is one device on one day, with one counted run, so the result may not hold elsewhere. A repeat with 75,000 shots is planned.
- The versions with and without the code ran on different qubits, and the paper's longer random circuits were not tested.

## About

I am Seolwon Lee. I studied computer science, am moving into physics, and ran this experiment during military service in South Korea.

I made the decisions, approved every hardware run and approved the conclusions. The design and analysis were worked out with Claude, and Claude Code wrote most of the code.

Built with Python and Qiskit. Commands to run it are in [details](docs/details.md#run-windows-from-this-folder), and every decision is in the [roadmap](docs/roadmap.md).
