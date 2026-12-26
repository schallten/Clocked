`timescale 1ns / 1ps

module tb;

    localparam integer FIB_9  = 34;
    localparam integer FIB_10 = 55;
    localparam integer MAX_CYCLES = 2000;

    reg  clk;
    reg  rst_n;
    wire [7:0] pc;
    wire [7:0] acc;
    wire [7:0] r0;
    wire [7:0] r1;
    wire [7:0] r2;
    wire [7:0] r3;
    wire z_flag;
    wire c_flag;
    wire halted;

    integer passed;
    integer failed;
    integer cycles;

    cpu_8bit dut (
        .clk(clk),
        .rst_n(rst_n),
        .pc(pc),
        .acc(acc),
        .r0(r0),
        .r1(r1),
        .r2(r2),
        .r3(r3),
        .z_flag(z_flag),
        .c_flag(c_flag),
        .halted(halted)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;

    initial begin
        $dumpfile("dump.vcd");
        $dumpvars(0, tb);

        passed = 0;
        failed = 0;
        cycles = 0;

        rst_n = 1'b0;
        repeat (2) @(posedge clk);
        #1;
        rst_n = 1'b1;

        while (halted !== 1'b1 && cycles < MAX_CYCLES) begin
            @(posedge clk);
            #1;
            cycles = cycles + 1;
        end

        if (halted !== 1'b1) begin
            $display("FAIL: CPU did not halt within %0d cycles (pc=%0d acc=%0d)", MAX_CYCLES, pc, acc);
            failed = failed + 1;
        end else begin
            $display("PASS: CPU halted after %0d cycles", cycles);
            passed = passed + 1;
        end

        if (dut.mem[8'h80] !== 8'd55) begin
            $display("FAIL: mem[0x80] is %0d, expected 55", dut.mem[8'h80]);
            failed = failed + 1;
        end else begin
            $display("PASS: fib(10) = 55 stored at mem[0x80]");
            passed = passed + 1;
        end

        if (r1 !== FIB_10) begin
            $display("FAIL: R1 is %0d, expected fib(10) = 55", r1);
            failed = failed + 1;
        end else begin
            $display("PASS: R1 = fib(10) = 55");
            passed = passed + 1;
        end

        if (r0 !== FIB_9) begin
            $display("FAIL: R0 is %0d, expected fib(9) = 34", r0);
            failed = failed + 1;
        end else begin
            $display("PASS: R0 = fib(9) = 34");
            passed = passed + 1;
        end

        if (acc !== FIB_10) begin
            $display("FAIL: ACC is %0d, expected 55", acc);
            failed = failed + 1;
        end else begin
            $display("PASS: ACC = 55");
            passed = passed + 1;
        end

        $display("STATE pc=%0d acc=%0d r0=%0d r1=%0d r2=%0d r3=%0d mem80=%0d cycles=%0d",
                 pc, acc, r0, r1, r2, r3, dut.mem[8'h80], cycles);

        if (failed == 0)
            $display("PASS: cpu_8bit_fib testbench finished (%0d checks)", passed);
        else
            $display("FAIL: cpu_8bit_fib testbench finished with %0d failure(s)", failed);

        $finish;
    end

endmodule
