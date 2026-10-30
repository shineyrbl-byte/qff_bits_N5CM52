OPENQASM 3.0;
include "stdgates.inc";
bit[46] mid;
bit[1] cut;
bit[14] out;
qubit[3] Q0_d;
qubit[2] Q0_c;
qubit[4] Q1_d;
qubit[2] Q1_c;
qubit[4] Q2_d;
qubit[2] Q2_c;
qubit[4] Q3_d;
qubit[2] Q3_c;
h Q1_d[0];
h Q1_d[1];
h Q1_d[2];
rx(1.3288440180585444) Q1_d[3];
h Q2_c[0];
cx Q2_c[0], Q1_c[0];
h Q1_c[1];
cx Q1_c[1], Q0_c[1];
cp(pi/4) Q1_d[2], Q1_d[3];
h Q1_d[2];
rx(1.7750876246372063) Q1_d[3];
cx Q1_d[0], Q1_c[1];
mid[2] = measure Q1_c[1];
reset Q1_c[1];
h Q1_c[1];
cx Q1_c[1], Q0_c[0];
if (mid[1]) {
  x Q1_c[0];
}
cp(pi/2) Q1_c[0], Q1_d[1];
h Q1_d[1];
h Q1_c[0];
mid[5] = measure Q1_c[0];
cp(pi/2) Q1_d[1], Q1_d[3];
h Q1_d[1];
rx(0.6367359812876761) Q1_d[3];
reset Q1_c[0];
if (mid[6]) {
  z Q1_d[0];
}
h Q1_d[0];
cp(pi/4) Q1_d[0], Q1_d[2];
h Q1_d[0];
h Q1_d[2];
cp(pi/8) Q1_d[0], Q1_d[1];
rx(2.1571533253380446) Q1_d[0];
h Q1_d[1];
cx Q1_d[3], Q1_c[1];
h Q1_d[3];
mid[9] = measure Q1_c[1];
mid[8] = measure Q1_d[3];
reset Q1_c[1];
reset Q1_d[3];
h Q2_c[1];
cx Q2_c[1], Q1_c[0];
h Q1_c[1];
cx Q1_c[1], Q0_c[0];
cx Q1_c[0], Q1_c[1];
h Q1_c[0];
mid[17] = measure Q1_c[1];
mid[16] = measure Q1_c[0];
reset Q1_c[1];
reset Q1_c[0];
h Q2_c[0];
cx Q2_c[0], Q1_c[1];
h Q1_c[0];
cx Q1_c[0], Q2_c[1];
if (mid[19]) {
  x Q1_c[1];
}
cp(pi/8) Q1_c[1], Q1_d[2];
h Q1_d[2];
h Q1_c[1];
mid[22] = measure Q1_c[1];
reset Q1_c[1];
cx Q1_d[0], Q1_c[0];
h Q1_c[1];
cx Q1_c[1], Q0_c[0];
mid[24] = measure Q1_c[0];
reset Q1_c[0];
cx Q1_d[1], Q1_c[1];
mid[29] = measure Q1_c[1];
if (mid[25]) {
  z Q1_d[0];
}
h Q1_d[0];
reset Q1_c[1];
h Q1_c[0];
cx Q1_c[0], Q0_c[1];
if (mid[32]) {
  z Q1_d[1];
}
h Q1_d[1];
cx Q1_d[2], Q1_c[0];
h Q0_c[0];
cx Q0_c[0], Q1_c[1];
mid[30] = measure Q1_c[0];
reset Q1_c[0];
h Q2_c[0];
cx Q2_c[0], Q1_c[0];
if (mid[33]) {
  z Q1_d[2];
}
h Q1_d[2];
cp(pi/4) Q1_d[0], Q1_d[2];
h Q1_d[0];
h Q1_d[2];
if (mid[35]) {
  x Q1_c[1];
}
if (mid[34]) {
  z Q1_c[1];
}
swap Q1_c[1], Q1_d[3];
cp(pi/8) Q1_d[3], Q1_d[1];
h Q0_c[0];
cx Q0_c[0], Q1_c[1];
h Q1_d[1];
h Q1_d[3];
cp(pi/4) Q1_d[0], Q1_d[1];
if (mid[36]) {
  x Q1_c[0];
}
cp(pi/4) Q1_c[0], Q1_d[3];
h Q1_c[0];
mid[37] = measure Q1_c[0];
reset Q1_c[0];
if (mid[38]) {
  x Q1_c[1];
}
cp(pi/8) Q1_c[1], Q1_d[2];
h Q1_c[1];
mid[43] = measure Q1_c[1];
reset Q1_c[1];
out[3] = measure Q1_d[0];
out[6] = measure Q1_d[1];
out[9] = measure Q1_d[3];
out[10] = measure Q1_d[2];
