`timescale 1ns / 1ps

// Turns a fast simulation clock into a slow LED blink.
// `led` toggles once every CLK_DIV clock cycles.
module led_blinker #(
    parameter integer CLK_DIV = 4
) (
    input  wire clk,
    input  wire rst_n,
    output reg  led
);

    reg [7:0] count;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            count <= 8'd0;
            led   <= 1'b0;
        end else if (count == CLK_DIV - 1) begin
            count <= 8'd0;
            led   <= ~led;
        end else begin
            count <= count + 8'd1;
        end
    end

endmodule
