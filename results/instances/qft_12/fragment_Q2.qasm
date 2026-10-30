OPENQASM 3.0;
include "stdgates.inc";
bit[44] mid;
bit[2] cut;
bit[12] out;
qubit[5] Q0_d;
qubit[2] Q0_c;
qubit[5] Q1_d;
qubit[2] Q1_c;
qubit[5] Q2_d;
qubit[2] Q2_c;
ry(0.8218787590475991) Q2_d[0];
ry(2.5579656050146995) Q2_d[1];
rz(1.8754751666228542) Q2_d[0];
rz(0.5775248971188099) Q2_d[1];
h Q2_c[0];
cx Q2_c[0], Q0_c[1];
cx Q2_d[1], Q2_c[0];
h Q0_c[0];
cx Q0_c[0], Q2_c[1];
mid[9] = measure Q2_c[0];
reset Q2_c[0];
h Q1_c[0];
cx Q1_c[0], Q2_c[0];
if (mid[11]) {
  z Q2_d[1];
}
rz(0.003067961575771383) Q2_d[1];
if (mid[13]) {
  x Q2_c[1];
}
if (mid[12]) {
  z Q2_c[1];
}
swap Q2_c[1], Q2_d[2];
h Q1_c[0];
cx Q1_c[0], Q2_c[1];
if (mid[15]) {
  x Q2_c[0];
}
if (mid[14]) {
  z Q2_c[0];
}
swap Q2_c[0], Q2_d[3];
h Q2_c[0];
cx Q2_c[0], Q0_c[1];
if (mid[17]) {
  x Q2_c[1];
}
if (mid[16]) {
  z Q2_c[1];
}
swap Q2_c[1], Q2_d[4];
cp(0.024543692606170175) Q2_d[2], Q2_d[4];
h Q1_c[1];
cx Q1_c[1], Q2_c[1];
cp(0.012271846303085088) Q2_d[1], Q2_d[4];
cx Q2_d[0], Q2_c[0];
mid[22] = measure Q2_c[0];
cp(0.006135923151542766) Q2_d[0], Q2_d[4];
reset Q2_c[0];
h Q2_c[0];
cx Q2_c[0], Q1_c[0];
if (mid[23]) {
  x Q2_c[1];
}
cp(pi/32) Q2_c[1], Q2_d[3];
cp(pi/64) Q2_d[2], Q2_d[3];
h Q2_c[1];
mid[26] = measure Q2_c[1];
cp(0.024543692606170175) Q2_d[1], Q2_d[3];
if (mid[25]) {
  z Q2_d[0];
}
cp(0.012271846303085088) Q2_d[0], Q2_d[3];
reset Q2_c[1];
cx Q2_d[2], Q2_c[0];
h Q2_c[1];
cx Q2_c[1], Q1_c[1];
mid[24] = measure Q2_c[0];
reset Q2_c[0];
cx Q2_d[1], Q2_c[1];
h Q1_c[0];
cx Q1_c[0], Q2_c[0];
h Q2_d[1];
mid[29] = measure Q2_c[1];
mid[28] = measure Q2_d[1];
if (mid[27]) {
  z Q2_d[2];
}
reset Q2_c[1];
reset Q2_d[1];
h Q2_c[1];
cx Q2_c[1], Q1_c[0];
if (mid[31]) {
  x Q2_c[0];
}
if (mid[30]) {
  z Q2_c[0];
}
swap Q2_c[0], Q2_d[1];
cp(pi/16) Q2_d[2], Q2_d[1];
cx Q2_d[0], Q2_c[1];
h Q1_c[1];
cx Q1_c[1], Q2_c[0];
mid[32] = measure Q2_c[1];
reset Q2_c[1];
h Q2_c[1];
cx Q2_c[1], Q1_c[0];
if (mid[34]) {
  z Q2_d[0];
}
if (mid[33]) {
  x Q2_c[0];
}
cp(pi/32) Q2_c[0], Q2_d[1];
cp(pi/64) Q2_d[0], Q2_d[1];
h Q2_c[0];
mid[38] = measure Q2_c[0];
reset Q2_c[0];
cx Q2_d[2], Q2_c[1];
h Q2_c[0];
cx Q2_c[0], Q1_c[1];
mid[35] = measure Q2_c[1];
reset Q2_c[1];
cx Q2_d[0], Q2_c[0];
mid[37] = measure Q2_c[0];
h Q1_c[0];
cx Q1_c[0], Q2_c[1];
if (mid[36]) {
  z Q2_d[2];
}
reset Q2_c[0];
h Q1_c[0];
cx Q1_c[0], Q2_c[0];
if (mid[39]) {
  x Q2_c[1];
}
cp(pi/2) Q2_c[1], Q2_d[2];
h Q2_d[2];
h Q2_c[1];
mid[40] = measure Q2_c[1];
reset Q2_c[1];
if (mid[41]) {
  x Q2_c[0];
}
cp(pi/2) Q2_c[0], Q2_d[2];
cp(pi/4) Q2_d[0], Q2_d[2];
h Q2_c[0];
mid[42] = measure Q2_c[0];
reset Q2_c[0];
if (mid[43]) {
  z Q2_d[0];
}
h Q2_d[0];
out[0] = measure Q2_d[0];
out[2] = measure Q2_d[2];
out[6] = measure Q2_d[1];
out[8] = measure Q2_d[3];
out[9] = measure Q2_d[4];
