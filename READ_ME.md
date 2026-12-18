# RISC-V Assembler (RV32I)

A two-pass assembler for the RISC-V RV32I base instruction set, written in Python. It reads assembly (`.s`) files, resolves labels, encodes all six instruction formats, and writes a `.hex` file that a Verilog CPU can load with `$readmemh`.

I built it while studying computer architecture, so that I could stop encoding instructions by hand when testing my single-cycle RISC-V CPU in Verilog.

## Features

- All six RV32I instruction formats: **R, I, S, B, U and J**
- **Labels** for branches and jumps (forward and backward), resolved with a two-pass design
- Register names as `x0`-`x31` or ABI names (`zero`, `ra`, `sp`, `t0`-`t6`, `s0`-`s11`, `a0`-`a7`, `fp`)
- Decimal, hexadecimal (`0x1F`) and binary (`0b101`) numbers
- `#` comments, and labels on their own line or in front of an instruction
- Pseudo-instructions: `nop`, `mv`, `li` (12-bit values), `j`, `ret`, `jal label`
- Clear errors with line numbers: unknown instruction or register, wrong operand count, immediate out of range, odd branch offset, undefined or duplicate label
- A unit-test suite whose expected encodings were cross-checked against LLVM's RISC-V assembler (`llvm-mc -triple=riscv32`)

## Usage

Requires Python 3.8 or newer. There are no other dependencies.

```
python rvasm.py prog.s prog.hex
```

Run the tests:

```
python test_rvasm.py -v
```

Use the output in Verilog:

```verilog
reg [31:0] imem [0:63];
initial $readmemh("prog.hex", imem);
```

## Example

`prog.s` adds 1 to 10 and stores the answer (55) in memory:

```
        addi x5, x0, 0        # sum = 0
        addi x6, x0, 1        # i = 1
        addi x7, x0, 11       # limit = 11
loop:   add  x5, x5, x6       # sum = sum + i
        addi x6, x6, 1        # i = i + 1
        blt  x6, x7, loop     # if i < 11, go back to loop
        sw   x5, 0x100(x0)    # memory[0x100] = sum
        lw   x8, 0x100(x0)    # read it back into x8
done:   jal  x0, done         # spin here forever
```

`prog.hex` (one 32-bit word per line):

```
00000293
00100313
00b00393
006282b3
00130313
fe734ce3
10502023
10002403
0000006f
```

## How it works

**Encoding.** Each instruction is 32 bits cut into fixed fields. Every encoder moves each field to its bit position with `<<` and joins the fields with `|`. For example, `add x7, x5, x6`:

```
(0 << 25) | (6 << 20) | (5 << 15) | (0 << 12) | (7 << 7) | 0b0110011 = 0x006283B3
```

| Format | Fields (high bit to low bit) | Used by |
|---|---|---|
| R | funct7, rs2, rs1, funct3, rd, opcode | `add`, `sub`, `and`, `or`, shifts, `slt` |
| I | imm[11:0], rs1, funct3, rd, opcode | `addi`, loads, `jalr`, shift-immediates |
| S | imm[11:5], rs2, rs1, funct3, imm[4:0], opcode | `sb`, `sh`, `sw` |
| B | imm[12], imm[10:5], rs2, rs1, funct3, imm[4:1], imm[11], opcode | `beq`, `bne`, `blt`, `bge`, `bltu`, `bgeu` |
| U | imm[31:12], rd, opcode | `lui`, `auipc` |
| J | imm[20], imm[10:1], imm[11], imm[19:12], rd, opcode | `jal` |

Negative immediates are masked to their field width before shifting, and every immediate is range-checked first, so an out-of-range value gives an error instead of a wrong instruction.

**Labels.** A branch needs the distance to a label that may be defined later in the file, so the file is read twice:

1. **Pass 1** counts addresses (0, 4, 8, ...) and records each label's address.
2. **Pass 2** encodes each instruction. Branch and jump offsets are `label_address - instruction_address`.

## Supported instructions

| Group | Instructions |
|---|---|
| Register-register | `add` `sub` `sll` `slt` `sltu` `xor` `srl` `sra` `or` `and` |
| Register-immediate | `addi` `slti` `sltiu` `xori` `ori` `andi` `slli` `srli` `srai` |
| Loads | `lb` `lh` `lw` `lbu` `lhu` |
| Stores | `sb` `sh` `sw` |
| Branches | `beq` `bne` `blt` `bge` `bltu` `bgeu` |
| Jumps | `jal` `jalr` |
| Upper immediate | `lui` `auipc` |
| Pseudo | `nop` `mv` `li` `j` `ret` |

## Limitations

- `li` only handles constants that fit in 12 bits. Larger values need `lui` + `addi` written by hand.
- No assembler directives (`.word`, `.data`, `.text`).
- No `ecall`, `ebreak` or `fence`, and no extensions (M, A, F, D, C, V).
- No `%hi()` / `%lo()` relocation syntax.

## Project files

| File | Purpose |
|---|---|
| `rvasm.py` | The assembler |
| `test_rvasm.py` | Unit tests for every format, edge cases, labels and error handling |
| `prog.s` | Sample program |
| `prog_expected.hex` | Expected assembler output for `prog.s` |

## Ideas for next steps

- Add a custom instruction (for example a multiply-accumulate in the custom opcode space)
- Support `li` for full 32-bit constants (`lui` + `addi` with sign correction)
- Add `.word` and `.data` directives
- Print a listing (address, hex word and source line)
