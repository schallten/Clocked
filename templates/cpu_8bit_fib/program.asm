; Compute Fibonacci numbers with the 8-bit Clocked CPU.
; a = R0, b = R1, loop counter = R2, constant 1 = R3.
; After 9 iterations: a = F(9) = 34, b = F(10) = 55.
; The result 55 is stored at memory address 0x80.

        LDI R0, 0        ; a = 0
        LDI R1, 1        ; b = 1
        LDI R2, 9        ; 9 iterations
        LDI R3, 1        ; constant 1 for the decrement

loop:
        MOV ACC, R0      ; ACC = a
        ADD R1           ; ACC = a + b (new value)
        MOV R0, R1       ; a = old b
        MOV R1, ACC      ; b = new value
        MOV ACC, R2      ; ACC = counter
        SUB R3           ; ACC = counter - 1 (sets Z when zero)
        MOV R2, ACC      ; counter = counter - 1
        JZ done
        JMP loop

done:
        MOV ACC, R1      ; ACC = F(10) = 55
        STORE [0x80]     ; mem[0x80] = 55
        HLT
