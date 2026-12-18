"""rvasm.py - Project 1: a RISC-V (RV32I) assembler in Python. STARTER CODE.

# ===== IDEA, in plain words =====
# In the ISA lesson you encoded "addi x5, x0, 5" by hand: cut 32 bits into fields,
# fill each field, glue them, read the hex. An assembler is just a program that does
# that gluing for you, for every line of a .s file.
# The gluing is done with two Python operators:
#     value << n   slides a field left by n bits, into its slot
#     a | b        drops two non-overlapping fields into one word
# So add x7, x5, x6 is literally:
#     (0 << 25) | (6 << 20) | (5 << 15) | (0 << 12) | (7 << 7) | 0b0110011 == 0x006283B3
#
# Labels are the one new idea. "blt x6, x7, loop" needs the distance to "loop",
# but loop might be defined further down the file. So we read the file twice:
#   Pass 1: walk the lines, count addresses (0, 4, 8...), remember where each label is.
#   Pass 2: encode each instruction. Now every label has a known address.
# Branch and jump offsets are relative: offset = label_address - this_instruction's_address.
#
# ===== THE FOUR FORMATS YOU WILL WRITE =====
# S (sw):  | imm[11:5] 7 | rs2 5 | rs1 5 | f3 3 | imm[4:0] 5 | opcode 7 |
#          The immediate is split so rs1/rs2 stay in the same bit slots as R-type.
# B (beq): | imm[12] | imm[10:5] | rs2 | rs1 | f3 | imm[4:1] | imm[11] | opcode |
#          Offsets are always even, so bit 0 is never stored. Range -4096..4094.
# U (lui): | imm[31:12] 20 | rd 5 | opcode 7 |      You pass the top 20 bits directly.
# J (jal): | imm[20] | imm[10:1] | imm[11] | imm[19:12] | rd | opcode |
#          Same "bit 0 not stored" idea, range -1048576..1048574.
# The bit scrambling in B and J looks strange, but it keeps the sign bit always at bit 31
# and lets the hardware reuse the same wires for most immediate bits. Cheaper decoder.
#
# ===== THE TRAPS =====
# 1. Negative numbers. Python ints are unbounded, so -4 is not 0xFFC by itself.
#    Mask first:  imm & 0xFFF  (12 bits),  offset & 0x1FFF (13 bits for B).
# 2. Extracting a range of bits: (value >> low) & mask.  imm[10:5] is (imm >> 5) & 0x3F.
# 3. imm[0] of B and J is never stored. imm[4:1] starts at (offset >> 1).
#
# ===== HOW TO RUN =====
#   python3 test_rvasm.py -v                   # see what passes. Steps 2-5 fail at first.
#   python3 test_rvasm.py -v Step2_SType        # work one step at a time
#   python3 rvasm.py prog.s prog.hex            # assemble a real file once Step 5 passes
# Then in Verilog, replace the hand-written imem lines with:
#   initial $readmemh("prog.hex", imem);
#
# ===== YOUR TURN, in order =====
#   Step 1  R and I types        already done, read encode_r and encode_i first
#   Step 2  encode_s             store instructions
#   Step 3  encode_b             branches, then labels work automatically
#   Step 4  encode_u, encode_j   lui, auipc, jal
#   Step 5  whole program        assemble prog.s and check prog.hex
# Each TODO is about 4 to 8 lines. rvasm_solution.py has answers; peek only when stuck.
"""
import re
import sys

# ---------------------------------------------------------------- registers
ABI = ["zero", "ra", "sp", "gp", "tp", "t0", "t1", "t2", "s0", "s1",
       "a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7",
       "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "s10", "s11",
       "t3", "t4", "t5", "t6"]
REGS = {f"x{i}": i for i in range(32)}
REGS.update({name: i for i, name in enumerate(ABI)})
REGS["fp"] = 8


class AsmError(Exception):
    pass


def reg(tok):
    tok = tok.strip().lower()
    if tok not in REGS:
        raise AsmError(f"unknown register '{tok}'")
    return REGS[tok]


def check_range(value, bits, signed, what):
    lo, hi = (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if signed else (0, (1 << bits) - 1)
    if not lo <= value <= hi:
        raise AsmError(f"{what} {value} does not fit in {bits} bits ({lo}..{hi})")


# ---------------------------------------------------------------- tables
#          name : (opcode, funct3, funct7)
R_OPS = {"add": (0b0110011, 0b000, 0b0000000), "sub": (0b0110011, 0b000, 0b0100000),
         "sll": (0b0110011, 0b001, 0b0000000), "slt": (0b0110011, 0b010, 0b0000000),
         "sltu": (0b0110011, 0b011, 0b0000000), "xor": (0b0110011, 0b100, 0b0000000),
         "srl": (0b0110011, 0b101, 0b0000000), "sra": (0b0110011, 0b101, 0b0100000),
         "or": (0b0110011, 0b110, 0b0000000), "and": (0b0110011, 0b111, 0b0000000)}
I_ALU = {"addi": 0b000, "slti": 0b010, "sltiu": 0b011, "xori": 0b100, "ori": 0b110, "andi": 0b111}
SHIFT_I = {"slli": (0b001, 0b0000000), "srli": (0b101, 0b0000000), "srai": (0b101, 0b0100000)}
LOADS = {"lb": 0b000, "lh": 0b001, "lw": 0b010, "lbu": 0b100, "lhu": 0b101}
STORES = {"sb": 0b000, "sh": 0b001, "sw": 0b010}
BRANCHES = {"beq": 0b000, "bne": 0b001, "blt": 0b100, "bge": 0b101, "bltu": 0b110, "bgeu": 0b111}
U_OPS = {"lui": 0b0110111, "auipc": 0b0010111}


# ---------------------------------------------------------------- encoders
def encode_r(funct7, rs2, rs1, funct3, rd, opcode):
    return (funct7 << 25) | (rs2 << 20) | (rs1 << 15) | (funct3 << 12) | (rd << 7) | opcode


def encode_i(imm, rs1, funct3, rd, opcode):
    check_range(imm, 12, True, "I-type immediate")
    return ((imm & 0xFFF) << 20) | (rs1 << 15) | (funct3 << 12) | (rd << 7) | opcode


def encode_s(imm, rs2, rs1, funct3, opcode):
    """S-type. Example: sw x7, 8(x2) -> encode_s(8, 7, 2, 0b010, 0b0100011) == 0x00712423"""
    check_range(imm, 12, True, "S-type offset")

    


    imm &= 0xFFF                    # keep 12 bits, so negatives work
    top = (imm >> 5) & 0x7F         # offset bits 11..5 (7 bits)
    low = imm & 0x1F                # offset bits 4..0  (5 bits)
    return (top << 25) | (rs2 << 20) | (rs1 << 15) | (funct3 << 12) | (low << 7) | opcode
    # TODO Step 2:
    #   1. imm &= 0xFFF                      (trap 1: make negatives into 12-bit patterns)
    #   2. top = (imm >> 5) & 0x7F  -> goes to bit 25
    #      low = imm & 0x1F         -> goes to bit 7
    #   3. glue top, rs2 (bit 20), rs1 (bit 15), funct3 (bit 12), low, opcode


 
def encode_b(offset, rs2, rs1, funct3, opcode):
    """B-type. Example: beq x5, x6, 8 -> encode_b(8, 6, 5, 0b000, 0b1100011) == 0x00628463"""
    if offset % 2:
        raise AsmError(f"branch offset {offset} is odd")
    check_range(offset, 13, True, "branch offset")
    o = offset & 0x1FFF
    return ((((o >> 12) & 1) << 31)
            | (((o >> 5) & 0x3F) << 25)
            | (rs2 << 20) | (rs1 << 15) | (funct3 << 12)
            | (((o >> 1) & 0xF) << 8)
            | (((o >> 11) & 1) << 7)
            | opcode)



def encode_u(imm20, rd, opcode):
    """U-type. Example: lui x10, 0x12345 -> encode_u(0x12345, 10, 0b0110111) == 0x12345537"""
    check_range(imm20, 20, False, "U-type immediate")
    return (imm20 << 12) | (rd << 7) | opcode


def encode_j(offset, rd, opcode):
    """J-type. Example: jal x1, 2048 -> encode_j(2048, 1, 0b1101111) == 0x001000EF"""
    if offset % 2:
        raise AsmError(f"jump offset {offset} is odd")
    check_range(offset, 21, True, "jump offset")
    o = offset & 0x1FFFFF
    return ((((o >> 20) & 1) << 31)
            | (((o >> 1) & 0x3FF) << 21)
            | (((o >> 11) & 1) << 20)
            | (((o >> 12) & 0xFF) << 12)
            | (rd << 7) | opcode)


# ---------------------------------------------------------------- parsing
def parse_int(tok):
    return int(tok.strip(), 0)          # handles 10, -4, 0x1F, 0b101


MEM_RE = re.compile(r"^\s*(-?\w+)?\s*\(\s*(\w+)\s*\)\s*$")


def parse_mem(tok):
    """'8(sp)' -> (8, 2).  '(sp)' -> (0, 2)."""
    m = MEM_RE.match(tok)
    if not m:
        raise AsmError(f"bad memory operand '{tok}', expected offset(reg)")
    return parse_int(m.group(1) or "0"), reg(m.group(2))


def target(tok, labels, pc):
    """A branch/jump target is a label or a numeric byte offset."""
    tok = tok.strip()
    if tok in labels:
        return labels[tok] - pc
    try:
        return parse_int(tok)
    except ValueError:
        raise AsmError(f"unknown label '{tok}'") from None


def clean_lines(text):
    """Yield (line_number, labels_on_line, instruction_text_or_None)."""
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#")[0].strip()
        labels = []
        while ":" in line:
            name, line = line.split(":", 1)
            labels.append(name.strip())
            line = line.strip()
        yield n, labels, (line or None)


def split_inst(line):
    parts = line.split(None, 1)
    mnem = parts[0].lower()
    ops = [o.strip() for o in parts[1].split(",")] if len(parts) > 1 else []
    return mnem, ops


def expand_pseudo(mnem, ops):
    """Turn a pseudo-instruction into one real instruction."""
    if mnem == "nop":
        return "addi", ["x0", "x0", "0"]
    if mnem == "mv":
        return "addi", [ops[0], ops[1], "0"]
    if mnem == "li":
        return "addi", [ops[0], "x0", ops[1]]           # small constants only (12-bit)
    if mnem == "j":
        return "jal", ["x0", ops[0]]
    if mnem == "ret":
        return "jalr", ["x0", "0(ra)"]
    if mnem == "jal" and len(ops) == 1:
        return "jal", ["ra", ops[0]]
    return mnem, ops


def need(ops, n, mnem):
    if len(ops) != n:
        raise AsmError(f"'{mnem}' expects {n} operands, got {len(ops)}")


def assemble_one(mnem, ops, labels, pc):
    mnem, ops = expand_pseudo(mnem, ops)
    if mnem in R_OPS:
        need(ops, 3, mnem)
        op, f3, f7 = R_OPS[mnem]
        return encode_r(f7, reg(ops[2]), reg(ops[1]), f3, reg(ops[0]), op)
    if mnem in I_ALU:
        need(ops, 3, mnem)
        return encode_i(parse_int(ops[2]), reg(ops[1]), I_ALU[mnem], reg(ops[0]), 0b0010011)
    if mnem in SHIFT_I:
        need(ops, 3, mnem)
        f3, f7 = SHIFT_I[mnem]
        shamt = parse_int(ops[2])
        check_range(shamt, 5, False, "shift amount")
        return encode_r(f7, shamt, reg(ops[1]), f3, reg(ops[0]), 0b0010011)
    if mnem in LOADS:
        need(ops, 2, mnem)
        off, base = parse_mem(ops[1])
        return encode_i(off, base, LOADS[mnem], reg(ops[0]), 0b0000011)
    if mnem == "jalr":
        if len(ops) == 2:
            off, base = parse_mem(ops[1])
        else:
            need(ops, 3, mnem)
            off, base = parse_int(ops[2]), reg(ops[1])
        return encode_i(off, base, 0b000, reg(ops[0]), 0b1100111)
    if mnem in STORES:
        need(ops, 2, mnem)
        off, base = parse_mem(ops[1])
        return encode_s(off, reg(ops[0]), base, STORES[mnem], 0b0100011)
    if mnem in BRANCHES:
        need(ops, 3, mnem)
        return encode_b(target(ops[2], labels, pc), reg(ops[1]), reg(ops[0]),
                        BRANCHES[mnem], 0b1100011)
    if mnem in U_OPS:
        need(ops, 2, mnem)
        return encode_u(parse_int(ops[1]), reg(ops[0]), U_OPS[mnem])
    if mnem == "jal":
        need(ops, 2, mnem)
        return encode_j(target(ops[1], labels, pc), reg(ops[0]), 0b1101111)
    raise AsmError(f"unknown instruction '{mnem}'")


def assemble(text):
    """Two passes. Pass 1 finds label addresses. Pass 2 encodes."""
    labels, pc = {}, 0
    insts = []
    for n, labs, line in clean_lines(text):           # ---- pass 1
        for lab in labs:
            if lab in labels:
                raise AsmError(f"line {n}: label '{lab}' defined twice")
            labels[lab] = pc
        if line:
            insts.append((n, pc, line))
            pc += 4
    words = []
    for n, pc, line in insts:                         # ---- pass 2
        try:
            words.append(assemble_one(*split_inst(line), labels, pc))
        except (AsmError, ValueError, IndexError) as e:
            raise AsmError(f"line {n}: {line!r}: {e}") from None
    return words


def to_hex(words):
    return "".join(f"{w:08x}\n" for w in words)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python3 rvasm.py input.s output.hex")
    with open(sys.argv[1]) as f:
        words = assemble(f.read())
    with open(sys.argv[2], "w") as f:
        f.write(to_hex(words))
    print(f"wrote {len(words)} instructions to {sys.argv[2]}")
