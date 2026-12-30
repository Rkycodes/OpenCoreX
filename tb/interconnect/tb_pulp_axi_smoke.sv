// SPDX-License-Identifier: MIT
// Standalone fabric probe. Both initiators and both targets are testbench stubs.
`include "axi/typedef.svh"
module tb_pulp_axi_smoke;
  timeunit 1ns; timeprecision 1ps;
  logic clk = 0, rst_n = 0;
  always #5 clk = ~clk;
  typedef logic [31:0] word_t;
  typedef logic [3:0] strb_t;
  typedef logic [0:0] bit_t;
  typedef logic [1:0] id_t;
  `AXI_TYPEDEF_ALL(s, word_t, bit_t, word_t, strb_t, bit_t)
  `AXI_TYPEDEF_ALL(m, word_t, id_t, word_t, strb_t, bit_t)
  `AXI_LITE_TYPEDEF_ALL(l, word_t, word_t, strb_t)
  s_req_t [1:0] req;
  s_req_t drive[2];
  s_resp_t [1:0] rsp, fabric_rsp;
  s_req_t [1:0] fabric_req;
  logic isolate_accel, accel_isolated;
  assign fabric_req[0]=req[0];
  assign rsp[0]=fabric_rsp[0];
  axi_isolate #(.NumPending(2), .TerminateTransaction(0), .AtopSupport(0),
    .AxiAddrWidth(32),.AxiDataWidth(32),.AxiIdWidth(1),.AxiUserWidth(1),
    .axi_req_t(s_req_t),.axi_resp_t(s_resp_t)) isolator (
    .clk_i(clk),.rst_ni(rst_n),.slv_req_i(req[1]),.slv_resp_o(rsp[1]),
    .mst_req_o(fabric_req[1]),.mst_resp_i(fabric_rsp[1]),
    .isolate_i(isolate_accel),.isolated_o(accel_isolated));
  m_req_t [1:0] mreq;
  m_resp_t [1:0] mrsp;
  l_req_t lr;
  l_resp_t ls;
  localparam axi_pkg::xbar_cfg_t Cfg = '{
    NoSlvPorts:2, NoMstPorts:2, MaxMstTrans:2, MaxSlvTrans:2,
    FallThrough:0, LatencyMode:axi_pkg::CUT_ALL_AX, PipelineStages:0,
    AxiIdWidthSlvPorts:1, AxiIdUsedSlvPorts:1, UniqueIds:0,
    AxiAddrWidth:32, AxiDataWidth:32, NoAddrRules:2
  };
  typedef axi_pkg::xbar_rule_32_t rule_t;
  localparam rule_t [1:0] Map = '{
    '{idx:1,start_addr:32'h40000000,end_addr:32'h40001000},
    '{idx:0,start_addr:0,end_addr:32'h00001000}
  };
  axi_xbar #(.Cfg(Cfg), .ATOPs(0), .rule_t(rule_t),
    .slv_aw_chan_t(s_aw_chan_t), .mst_aw_chan_t(m_aw_chan_t), .w_chan_t(s_w_chan_t),
    .slv_b_chan_t(s_b_chan_t), .mst_b_chan_t(m_b_chan_t), .slv_ar_chan_t(s_ar_chan_t),
    .mst_ar_chan_t(m_ar_chan_t), .slv_r_chan_t(s_r_chan_t), .mst_r_chan_t(m_r_chan_t),
    .slv_req_t(s_req_t), .slv_resp_t(s_resp_t), .mst_req_t(m_req_t), .mst_resp_t(m_resp_t))
  xbar(.clk_i(clk),.rst_ni(rst_n),.test_i(1'b0),.slv_ports_req_i(fabric_req),
    .slv_ports_resp_o(fabric_rsp),.mst_ports_req_o(mreq),.mst_ports_resp_i(mrsp),
    .addr_map_i(Map),.en_default_mst_port_i('0),.default_mst_port_i('0));

  bit ram_aw, ram_w, ram_b, ram_r;
  word_t ram_addr, ram_data, ram_out, words[1024];
  id_t ram_bid, ram_rid;
  always_comb begin
    mrsp[0]='0;
    mrsp[0].aw_ready=rst_n && !ram_aw && !ram_b;
    mrsp[0].w_ready=rst_n && !ram_w && !ram_b;
    mrsp[0].ar_ready=rst_n && !ram_r;
    mrsp[0].r_valid=ram_r; mrsp[0].r.last=1;
    mrsp[0].r.data=ram_out; mrsp[0].r.id=ram_rid;
    mrsp[0].b_valid=ram_b; mrsp[0].b.id=ram_bid;
  end
  always @(posedge clk) begin
    if (!rst_n) begin ram_aw<=0; ram_w<=0; ram_b<=0; ram_r<=0; end
    else begin
      if (mreq[0].aw_valid && mrsp[0].aw_ready) begin
        ram_addr<=mreq[0].aw.addr; ram_bid<=mreq[0].aw.id; ram_aw<=1;
      end
      if (mreq[0].w_valid && mrsp[0].w_ready) begin ram_data<=mreq[0].w.data; ram_w<=1; end
      if (ram_aw && ram_w && !ram_b) begin
        words[ram_addr[11:2]]<=ram_data; ram_aw<=0; ram_w<=0; ram_b<=1;
      end
      if (ram_b && mreq[0].b_ready) ram_b<=0;
      if (mreq[0].ar_valid && mrsp[0].ar_ready) begin
        ram_out<=words[mreq[0].ar.addr[11:2]]; ram_rid<=mreq[0].ar.id; ram_r<=1;
      end
      if (ram_r && mreq[0].r_ready) ram_r<=0;
    end
  end

  axi_to_axi_lite #(.AxiAddrWidth(32),.AxiDataWidth(32),.AxiIdWidth(2),.AxiUserWidth(1),
    .AxiMaxWriteTxns(2),.AxiMaxReadTxns(2),.full_req_t(m_req_t),.full_resp_t(m_resp_t),
    .lite_req_t(l_req_t),.lite_resp_t(l_resp_t))
  conv(.clk_i(clk),.rst_ni(rst_n),.test_i(1'b0),.slv_req_i(mreq[1]),.slv_resp_o(mrsp[1]),
    .mst_req_o(lr),.mst_resp_i(ls));

  bit ah, wh, bv, rv, read_error, write_error;
  word_t addr, value, reg_data;
  int cycle, writes;
  always_comb begin
    ls='0;
    ls.aw_ready=!ah && !bv && cycle%3==0;
    ls.w_ready=!wh && !bv && cycle%4==1;
    ls.ar_ready=!rv && cycle%3==1;
    ls.r_valid=rv;
    ls.r.data=reg_data;
    ls.b_valid=bv;
    ls.b.resp=write_error ? 2'd2 : 2'd0;
    ls.r.resp=read_error ? 2'd2 : 2'd0;
  end
  always @(posedge clk) if (rst_n) begin
    cycle <= cycle+1;
    if (lr.aw_valid && ls.aw_ready) begin addr<=lr.aw.addr; ah<=1; end
    if (lr.w_valid && ls.w_ready) begin value<=lr.w.data; wh<=1; end
    if (ah && wh && !bv) begin
      assert (addr==32'h40000018 || addr==32'h40000020) else $fatal(1,"wrong Lite write address");
      write_error<=addr==32'h40000020;
      if (addr==32'h40000018) begin reg_data<=value; writes<=writes+1; end
      ah<=0; wh<=0; bv<=1;
    end
    if (bv && lr.b_ready) bv<=0;
    if (lr.ar_valid && ls.ar_ready) begin
      assert (lr.ar.addr==32'h4000001c || lr.ar.addr==32'h40000020) else $fatal(1,"wrong Lite read address");
      read_error<=lr.ar.addr==32'h40000020;
      rv<=1;
    end
    if (rv && lr.r_ready) rv<=0;
  end

  int phase;
  logic [1:0] done, aw_seen, w_seen, ar_seen;
  int age;
  wire advance = (&done) && (phase!=8 || accel_isolated);
  assign isolate_accel = (phase==8 && aw_seen[1]) || phase==9;
  assign req = {drive[1], drive[0]};
  for (genvar i=0;i<2;i++) begin : source
    wire write_phase = phase==0 || ((phase==2 || phase==5) && i==0) || (phase==8 && i==1);
    wire read_phase = phase==1 || phase==3 || ((phase==4 || phase==6 || phase==7 || phase==8 || phase==9) && i==0) || (phase==10 && i==1);
    word_t address, expected;
    always_comb begin
      address=32'h100; expected=32'hface1234;
      if (i==0) begin
        case (phase)
          0: begin address=32'h40000018; expected=32'hcafef00d; end
          1: begin address=32'h4000001c; expected=32'hcafef00d; end
          2,3: begin address=32'h104; expected=32'hba5e5678; end
          4: address=32'h70000000;
          5,6: address=32'h40000020;
          7: begin address=32'h4000001c; expected=32'hcafef00d; end
          default: ;
        endcase
      end
      if (phase>=8 && !(phase==8 && i==0)) begin address=32'h108; expected=32'h1234fedc; end
      drive[i]='0;
      if (rst_n && !done[i]) begin
        drive[i].aw.addr=address; drive[i].aw.size=2; drive[i].aw.burst=1;
        drive[i].aw_valid=write_phase && !aw_seen[i] && (i==1 || phase==5 || age>=3);
        drive[i].w.data=expected; drive[i].w.strb='1; drive[i].w.last=1;
        drive[i].w_valid=write_phase && !w_seen[i] && ((i==0 && phase!=5) || age>=(phase==8 ? 18 : 3));
        drive[i].b_ready=write_phase && age>=14;
        drive[i].ar.addr=address; drive[i].ar.size=2; drive[i].ar.burst=1;
        drive[i].ar_valid=read_phase && !ar_seen[i];
        drive[i].r_ready=read_phase && age>=12;
      end
    end
    always @(posedge clk) begin
      if (!rst_n || advance) begin
        done[i]<=0; aw_seen[i]<=0; w_seen[i]<=0; ar_seen[i]<=0;
      end else begin
        if (!write_phase && !read_phase) done[i]<=1;
        if (drive[i].aw_valid && rsp[i].aw_ready) aw_seen[i]<=1;
        if (drive[i].w_valid && rsp[i].w_ready) w_seen[i]<=1;
        if (drive[i].ar_valid && rsp[i].ar_ready) ar_seen[i]<=1;
        if (drive[i].b_ready && rsp[i].b_valid) begin
          assert(rsp[i].b.resp==(phase==5 ? 2'd2 : 2'd0) && rsp[i].b.id==0) else $fatal(1,"write response");
          done[i]<=1;
        end
        if (drive[i].r_ready && rsp[i].r_valid) begin
          assert(rsp[i].r.id==0 && rsp[i].r.last && rsp[i].r.resp==(phase==4 ? 2'd3 : phase==6 ? 2'd2 : 2'd0))
            else $fatal(1,"read response i=%0d phase=%0d",i,phase);
          if (phase!=4 && phase!=6) assert(rsp[i].r.data==expected)
            else $fatal(1,"read data i=%0d phase=%0d expected=%h actual=%h",i,phase,expected,rsp[i].r.data);
          if (phase==8 && i==0) assert(isolate_accel && !done[1]) else $fatal(1,"CPU did not progress during drain");
          if (phase==9 && i==0) assert(accel_isolated) else $fatal(1,"accelerator port reopened early");
          done[i]<=1;
        end
      end
    end
  end
  always @(posedge clk) if (!rst_n) begin phase<=0; age<=0; end
    else if (advance) begin
      case (phase)
        1: $display("PASS: concurrent RAM and AXI-Lite traffic under staggered AW/W and B/R stalls");
        3: $display("PASS: contending RAM reads routed to two initiators with identical source IDs");
        4: begin
          assert(writes==1) else $fatal(1,"duplicate register write");
          $display("PASS: unmapped DECERR and exactly one register write");
        end
        7: begin
          assert(writes==1) else $fatal(1,"rejected write changed register");
          $display("PASS: AXI-Lite read and write SLVERR propagate; subsequent successful access works");
        end
        8: $display("PASS: isolated accelerator drained accepted AW, delayed W and B while CPU completed RAM read");
        9: $display("PASS: CPU read committed accelerator data while accelerator port remained isolated");
        10: begin $display("PASS: accelerator port reopened and read committed data"); $finish; end
        default: ;
      endcase
      phase<=phase+1; age<=0;
    end else age<=age+1;
  always @(posedge clk) if (phase==8 && accel_isolated)
    assert(done[1]) else $fatal(1,"isolation before write completion");
  initial begin repeat(4) @(negedge clk); rst_n=1; end
  initial begin #20000; $fatal(1,"traffic watchdog"); end
endmodule