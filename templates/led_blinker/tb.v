`timescale 1ns / 1ps

module tb;

    localparam integer CLK_DIV = 4;

    reg  clk;
    reg  rst_n;
    wire led;

    integer passed;
    integer failed;

    led_blinker #(
        .CLK_DIV(CLK_DIV)
    ) dut (
        .clk(clk),
        .rst_n(rst_n),
        .led(led)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;

    task automatic wait_clocks(input integer n);
        integer i;
        begin
            for (i = 0; i < n; i = i + 1)
                @(posedge clk);
        end
    endtask

    initial begin
        $dumpfile("dump.vcd");
        $dumpvars(0, tb);

        passed = 0;
        failed = 0;

        // Reset: LED must be off.
        rst_n = 1'b0;
        wait_clocks(2);
        #1;
        if (led !== 1'b0) begin
            $display("FAIL: led is not 0 during reset (led=%b)", led);
            failed = failed + 1;
        end else begin
            $display("PASS: led is 0 during reset");
            passed = passed + 1;
        end

        // Release reset: LED stays off for CLK_DIV clocks, then turns on.
        rst_n = 1'b1;
        wait_clocks(CLK_DIV);
        #1;
        if (led !== 1'b1) begin
            $display("FAIL: led did not turn on after %0d clocks (led=%b)", CLK_DIV, led);
            failed = failed + 1;
        end else begin
            $display("PASS: led turned on after %0d clocks", CLK_DIV);
            passed = passed + 1;
        end

        // Next period: LED turns off.
        wait_clocks(CLK_DIV);
        #1;
        if (led !== 1'b0) begin
            $display("FAIL: led did not turn off after %0d more clocks (led=%b)", CLK_DIV, led);
            failed = failed + 1;
        end else begin
            $display("PASS: led turned off after %0d more clocks", CLK_DIV);
            passed = passed + 1;
        end

        // And on again.
        wait_clocks(CLK_DIV);
        #1;
        if (led !== 1'b1) begin
            $display("FAIL: led did not turn on again (led=%b)", led);
            failed = failed + 1;
        end else begin
            $display("PASS: led turned on again");
            passed = passed + 1;
        end

        $display("STATE led=%0d count=%0d passed=%0d failed=%0d", led, dut.count, passed, failed);

        if (failed == 0)
            $display("PASS: led_blinker testbench finished (%0d checks)", passed);
        else
            $display("FAIL: led_blinker testbench finished with %0d failure(s)", failed);

        $finish;
    end

endmodule
