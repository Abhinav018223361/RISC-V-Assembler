# prog.s - sum 1 + 2 + ... + 10 and store the answer (55) at address 0x100
        addi x5, x0, 0        # x5 = sum = 0
        addi x6, x0, 1        # x6 = i = 1
        addi x7, x0, 11       # x7 = limit = 11
loop:   add  x5, x5, x6       # sum = sum + i
        addi x6, x6, 1        # i = i + 1
        blt  x6, x7, loop     # if i < 11, go back to loop
        sw   x5, 0x100(x0)    # memory[0x100] = 55
        lw   x8, 0x100(x0)    # read it back into x8
done:   jal  x0, done         # spin here forever (the "halt")
