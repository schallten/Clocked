`timescale 1ns / 1ps

// Minimal 8-bit CPU for the Clocked ISA.
// Registers: R0-R3, ACC, PC, flags Z and C. Memory: 256 bytes, loaded from
// program.hex with $readmemh. See backend/app/assembler/isa_8bit.py.
module cpu_8bit (
    input  wire       clk,
    input  wire       rst_n,
    output wire [7:0] pc,
    output wire [7:0] acc,
    output wire [7:0] r0,
    output wire [7:0] r1,
    output wire [7:0] r2,
    output wire [7:0] r3,
    output wire       z_flag,
    output wire       c_flag,
    output wire       halted
);

    reg [7:0] mem [0:255];
    reg [7:0] pc_reg;
    reg [7:0] acc_reg;
    reg [7:0] regs [0:3];
    reg       z_reg;
    reg       c_reg;
    reg       halted_reg;

    initial begin
        $readmemh("program.hex", mem);
    end

    assign pc     = pc_reg;
    assign acc    = acc_reg;
    assign r0     = regs[0];
    assign r1     = regs[1];
    assign r2     = regs[2];
    assign r3     = regs[3];
    assign z_flag = z_reg;
    assign c_flag = c_reg;
    assign halted = halted_reg;

    wire [7:0] instr_op = mem[pc_reg];
    wire [7:0] instr_arg = mem[pc_reg + 8'd1];
    wire [3:0] opcode = instr_op[7:4];
    wire [1:0] rd_sel = instr_op[1:0];

    function [7:0] read_reg(input [3:0] idx);
        begin
            case (idx)
                4'd0: read_reg = regs[0];
                4'd1: read_reg = regs[1];
                4'd2: read_reg = regs[2];
                4'd3: read_reg = regs[3];
                4'd4: read_reg = acc_reg;
                default: read_reg = 8'd0;
            endcase
        end
    endfunction

    wire [8:0] add_result = {1'b0, acc_reg} + {1'b0, regs[rd_sel]};
    wire [7:0] sub_result = acc_reg - regs[rd_sel];
    wire [7:0] mov_value = read_reg(instr_arg[3:0]);

    reg [7:0] next_pc;
    always @(*) begin
        next_pc = pc_reg + 8'd2;
        if (opcode == 4'h6)
            next_pc = instr_arg;
        else if (opcode == 4'h7 && z_reg)
            next_pc = instr_arg;
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            pc_reg     <= 8'd0;
            acc_reg    <= 8'd0;
            regs[0]    <= 8'd0;
            regs[1]    <= 8'd0;
            regs[2]    <= 8'd0;
            regs[3]    <= 8'd0;
            z_reg      <= 1'b0;
            c_reg      <= 1'b0;
            halted_reg <= 1'b0;
        end else if (!halted_reg) begin
            pc_reg <= next_pc;
            case (opcode)
                4'h0: begin
                    // NOP
                end
                4'h1: begin
                    // LDI Rd, imm
                    regs[rd_sel] <= instr_arg;
                    z_reg <= (instr_arg == 8'd0);
                end
                4'h2: begin
                    // ADD Rd
                    acc_reg <= add_result[7:0];
                    c_reg   <= add_result[8];
                    z_reg   <= (add_result[7:0] == 8'd0);
                end
                4'h3: begin
                    // SUB Rd
                    acc_reg <= sub_result;
                    c_reg   <= (acc_reg >= regs[rd_sel]);
                    z_reg   <= (sub_result == 8'd0);
                end
                4'h4: begin
                    // LOAD [addr]
                    acc_reg <= mem[instr_arg];
                    z_reg   <= (mem[instr_arg] == 8'd0);
                end
                4'h5: begin
                    // STORE [addr]
                    mem[instr_arg] <= acc_reg;
                end
                4'h6: begin
                    // JMP addr (next_pc already holds it)
                end
                4'h7: begin
                    // JZ addr (next_pc already holds it)
                end
                4'h8: begin
                    // HLT
                    halted_reg <= 1'b1;
                end
                4'h9: begin
                    // MOV Rd, Rs
                    case (instr_arg[7:4])
                        4'd0: regs[0] <= mov_value;
                        4'd1: regs[1] <= mov_value;
                        4'd2: regs[2] <= mov_value;
                        4'd3: regs[3] <= mov_value;
                        4'd4: acc_reg <= mov_value;
                        default: ;
                    endcase
                    z_reg <= (mov_value == 8'd0);
                end
                default: begin
                    // Unknown opcode: acts as NOP.
                end
            endcase
        end
    end

endmodule
