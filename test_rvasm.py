"""test_rvasm.py - tests for Project 1. Every expected number below was checked
against LLVM's RISC-V assembler (llvm-mc -triple=riscv32).

Run all:        python3 test_rvasm.py -v
Run one step:   python3 test_rvasm.py -v Step2_SType
Test solution:  RVASM=rvasm_solution python3 test_rvasm.py -v
"""
import importlib
import os
import unittest

asm = importlib.import_module(os.environ.get("RVASM", "rvasm"))


def enc(line, labels=None, pc=0):
    """Assemble one line and return the 32-bit word."""
    mnem, ops = asm.split_inst(line)
    return asm.assemble_one(mnem, ops, labels or {}, pc)


class Step1_RandIType(unittest.TestCase):
    """Already working in the starter. These are the encodings from the ISA lesson."""
    def test_lesson_encodings(self):
        self.assertEqual(enc("addi x5, x0, 5"), 0x00500293)
        self.assertEqual(enc("addi x6, x0, 3"), 0x00300313)
        self.assertEqual(enc("add x7, x5, x6"), 0x006283B3)
        self.assertEqual(enc("sub x8, x5, x6"), 0x40628433)
        self.assertEqual(enc("addi x10, x0, 7"), 0x00700513)

    def test_negative_immediate(self):
        self.assertEqual(enc("addi x5, x5, -1"), 0xFFF28293)

    def test_abi_names(self):
        self.assertEqual(enc("add t2, t0, t1"), 0x006283B3)   # t0=x5, t1=x6, t2=x7

    def test_shifts_and_loads(self):
        self.assertEqual(enc("srai x5, x6, 3"), 0x40335293)
        self.assertEqual(enc("slli x5, x6, 31"), 0x01F31293)
        self.assertEqual(enc("lw x8, 256(x0)"), 0x10002403)
        self.assertEqual(enc("jalr x0, 0(x1)"), 0x00008067)


class Step2_SType(unittest.TestCase):
    def test_store_word(self):
        self.assertEqual(enc("sw x7, 8(x2)"), 0x00712423)

    def test_negative_offset(self):
        self.assertEqual(enc("sw x5, -4(x8)"), 0xFE542E23)

    def test_byte_and_half(self):
        self.assertEqual(enc("sb x6, 0(x10)"), 0x00650023)
        self.assertEqual(enc("sh x1, 2047(x31)"), 0x7E1F9FA3)

    def test_most_negative(self):
        self.assertEqual(enc("sw x5, -2048(x2)"), 0x80512023)


class Step3_BType(unittest.TestCase):
    def test_numeric_offsets(self):
        self.assertEqual(enc("beq x5, x6, 8"), 0x00628463)
        self.assertEqual(enc("bne x5, x0, -8"), 0xFE029CE3)
        self.assertEqual(enc("blt x6, x7, -12"), 0xFE734AE3)

    def test_edges(self):
        self.assertEqual(enc("bge x1, x2, 4094"), 0x7E20DFE3)     # largest forward
        self.assertEqual(enc("bltu x3, x4, -4096"), 0x8041E063)  # largest backward
        self.assertEqual(enc("bgeu x10, x11, 2048"), 0x00B570E3) # only bit 11 set

    def test_label_backward(self):
        # loop is at address 12, the branch is at address 20, so offset = -8
        self.assertEqual(enc("blt x6, x7, loop", {"loop": 12}, pc=20), 0xFE734CE3)


class Step4_UandJType(unittest.TestCase):
    def test_lui_auipc(self):
        self.assertEqual(enc("lui x10, 0x12345"), 0x12345537)
        self.assertEqual(enc("lui x5, 0xFFFFF"), 0xFFFFF2B7)
        self.assertEqual(enc("auipc x1, 1"), 0x00001097)

    def test_jal(self):
        self.assertEqual(enc("jal x1, 2048"), 0x001000EF)
        self.assertEqual(enc("jal x0, -4"), 0xFFDFF06F)
        self.assertEqual(enc("jal x0, 0"), 0x0000006F)        # jump to itself = halt

    def test_jal_edges(self):
        self.assertEqual(enc("jal x5, 1048574"), 0x7FFFF2EF)
        self.assertEqual(enc("jal x5, -1048576"), 0x800002EF)


class Step5_WholeProgram(unittest.TestCase):
    PROG = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prog.s")).read()
    EXPECTED = [0x00000293, 0x00100313, 0x00B00393, 0x006282B3, 0x00130313,
                0xFE734CE3, 0x10502023, 0x10002403, 0x0000006F]

    def test_prog_s(self):
        self.assertEqual(asm.assemble(self.PROG), self.EXPECTED)

    def test_hex_format(self):
        self.assertEqual(asm.to_hex([0x00500293, 0x006283B3]), "00500293\n006283b3\n")

    def test_errors(self):
        for bad in ["addi x5, x0, 4096", "add x5, x6", "foo x1, x2, x3",
                    "add x5, x6, x99", "beq x1, x2, nowhere", "beq x1, x2, 3"]:
            with self.assertRaises(asm.AsmError, msg=bad):
                asm.assemble(bad)


if __name__ == "__main__":
    unittest.main()
