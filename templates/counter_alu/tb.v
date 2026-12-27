`timescale 1ns / 1ps

module tb;

    reg        clk;
    reg        rst_n;
    reg  [3:0] a;
    reg  [3:0] b;
    reg        sub;
    wire [4:0] alu_out;
    wire [3:0] count;
    wire       zero;

    integer passed;
    integer failed;
    integer i;

    counter_alu dut (
        .clk(clk),
        .rst_n(rst_n),
        .a(a),
        .b(b),
        .sub(sub),
        .alu_out(alu_out),
        .count(count),
        .zero(zero)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;

    initial begin
        $dumpfile("dump.vcd");
        $dumpvars(0, tb);

        passed = 0;
        failed = 0;
        a = 4'd0;
        b = 4'd0;
        sub = 1'b0;

        rst_n = 1'b0;
        repeat (2) @(posedge clk);
        #1;
        rst_n = 1'b1;

        // Counter counts clock edges after reset.
        repeat (5) @(posedge clk);
        #1;
        if (count !== 4'd5) begin
            $display("FAIL: count is %0d after 5 clocks, expected 5", count);
            failed = failed + 1;
        end else begin
            $display("PASS: count is 5 after 5 clocks");
            passed = passed + 1;
        end

        // Addition: 3 + 4 = 7.
        a = 4'd3;
        b = 4'd4;
        sub = 1'b0;
        #1;
        if (alu_out !== 5'd7) begin
            $display("FAIL: 3 + 4 gives %0d, expected 7", alu_out);
            failed = failed + 1;
        end else begin
            $display("PASS: 3 + 4 = 7");
            passed = passed + 1;
        end

        // Subtraction: 7 - 2 = 5.
        a = 4'd7;
        b = 4'd2;
        sub = 1'b1;
        #1;
        if (alu_out !== 5'd5) begin
            $display("FAIL: 7 - 2 gives %0d, expected 5", alu_out);
            failed = failed + 1;
        end else begin
            $display("PASS: 7 - 2 = 5");
            passed = passed + 1;
        end

        // Zero flag: 6 - 6 = 0.
        a = 4'd6;
        b = 4'd6;
        sub = 1'b1;
        #1;
        if (zero !== 1'b1 || alu_out !== 5'd0) begin
            $display("FAIL: 6 - 6 gives alu_out=%0d zero=%b, expected 0 and 1", alu_out, zero);
            failed = failed + 1;
        end else begin
            $display("PASS: 6 - 6 = 0 sets zero flag");
            passed = passed + 1;
        end

        // Counter wraps from 15 back to 0.
        sub = 1'b0;
        a = 4'd0;
        b = 4'd0;
        repeat (10) @(posedge clk);
        #1;
        if (count !== 4'd15) begin
            $display("FAIL: count is %0d after 15 clocks, expected 15", count);
            failed = failed + 1;
        end else begin
            $display("PASS: count is 15 after 15 clocks");
            passed = passed + 1;
        end
        @(posedge clk);
        #1;
        if (count !== 4'd0) begin
            $display("FAIL: count is %0d after wrap, expected 0", count);
            failed = failed + 1;
        end else begin
            $display("PASS: count wraps to 0 after 15");
            passed = passed + 1;
        end

        $display("STATE alu_out=%0d count=%0d zero=%0d passed=%0d failed=%0d",
                 alu_out, count, zero, passed, failed);

        if (failed == 0)
            $display("PASS: counter_alu testbench finished (%0d checks)", passed);
        else
            $display("FAIL: counter_alu testbench finished with %0d failure(s)", failed);

        $finish;
    end

endmodule
