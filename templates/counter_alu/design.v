`timescale 1ns / 1ps

// Combinational 4-bit ALU (add or subtract) plus a 4-bit cycle counter.
module counter_alu (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [3:0] a,
    input  wire [3:0] b,
    input  wire       sub,
    output reg  [4:0] alu_out,
    output reg  [3:0] count,
    output wire       zero
);

    always @(*) begin
        if (sub)
            alu_out = {1'b0, a} - {1'b0, b};
        else
            alu_out = {1'b0, a} + {1'b0, b};
    end

    assign zero = (alu_out == 5'd0);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            count <= 4'd0;
        else
            count <= count + 4'd1;
    end

endmodule
